"""Sequential background rendering and cooperative chunk-level cancellation."""
from __future__ import annotations
from pathlib import Path
from threading import Event

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
from .batch_join import assemble_batch
from .engine import Engine, GenerationCancelled
from .jobs import NarrationJob
from .error_messages import friendly_generation_error
from .rocm import ExternalSession, session_key
from .qwen_batch import QwenBatchJob, render_qwen_batch
from .native_vulkan import NativeVulkanCancelled


class RenderWorker(QObject):
    message = pyqtSignal(str)
    progress = pyqtSignal(int, int)
    job_started = pyqtSignal(str)
    job_finished = pyqtSignal(str, str, str)  # id, output, error
    batch_joined = pyqtSignal(object, str)  # consumed part job IDs, final recording
    done = pyqtSignal()

    def __init__(self, jobs: list[NarrationJob], assemblies=None, prior_results=None):
        super().__init__()
        self.jobs = jobs[:]
        self.assemblies = dict(assemblies or {})
        self.available = dict(prior_results or {})
        self.cancel_event = Event()

    def cancel(self):
        self.cancel_event.set()

    @pyqtSlot()
    def run(self):
        engine = Engine()
        message, progress, cancelled = self.message.emit, self.progress.emit, self.cancel_event.is_set
        external = None

        def close_external():
            nonlocal external
            if external is not None:
                active, external = external, None
                active.__exit__(None, None, None)

        try:
            skip = 0
            for index, job in enumerate(self.jobs):
                if cancelled():
                    break
                if index < skip:
                    continue
                if isinstance(job, QwenBatchJob):
                    group = [job]
                    for candidate in self.jobs[index+1:]:
                        if (not isinstance(candidate, QwenBatchJob) or candidate.settings != job.settings or
                                Path(candidate.output_path).parent != Path(job.output_path).parent):
                            break
                        group.append(candidate)
                    skip = index + len(group)
                    close_external()
                    if not self._run_qwen(group, cancelled, message):
                        break
                    continue
                next_job = self.jobs[index+1] if index+1 < len(self.jobs) else None
                keep_after = (job.device == 'rocm' and next_job is not None
                              and next_job.device == 'rocm' and session_key(job) == session_key(next_job))
                self.job_started.emit(job.job_id)
                try:
                    if external is not None and (job.device != 'rocm' or external.key != session_key(job)):
                        close_external()
                    if job.device == 'rocm' and (external is not None or keep_after):
                        if external is None:
                            external = ExternalSession(message, cancelled)
                        path = external.render(job, progress)
                    else:
                        path = engine.render(job, message, progress, cancelled)
                except GenerationCancelled:
                    self.job_finished.emit(job.job_id, "", "Cancelled")
                    break
                except Exception as exc:
                    error = friendly_generation_error(exc)
                    self.job_finished.emit(job.job_id, "", error)
                    message(f"ERROR: {error}")
                    if job.device == 'rocm':
                        # Never reload silently after failure or continue with an unproved child.
                        break
                else:
                    self.available[job.job_id] = path
                    self.job_finished.emit(job.job_id, str(path), "")
                    if external is not None and not keep_after:
                        try:
                            close_external()
                        except Exception as exc:
                            message(f"ERROR: Could not stop the owned ROCm worker: {exc}")
                            break
                    if (plan := self.assemblies.get(job.job_id)) is not None:
                        self._assemble(plan)
        finally:
            try:
                close_external()
            except Exception as exc:
                message(f"ERROR: Could not stop the owned ROCm worker: {exc}")
            finally:
                self.done.emit()

    def _run_qwen(self, jobs, cancelled, message):
        self.job_started.emit(jobs[0].job_id)
        complete = 0
        try:
            for job, path in render_qwen_batch(jobs, self.cancel_event, message):
                if complete:
                    self.job_started.emit(job.job_id)
                self.available[job.job_id] = path
                self.job_finished.emit(job.job_id, str(path), "")
                complete += 1
                if (plan := self.assemblies.get(job.job_id)) is not None:
                    self._assemble(plan)
        except NativeVulkanCancelled:
            if complete < len(jobs):
                self.job_finished.emit(jobs[complete].job_id, "", "Cancelled")
            return False
        except Exception as exc:
            error = friendly_generation_error(exc)
            if complete < len(jobs):
                self.job_finished.emit(jobs[complete].job_id, "", error)
            message(f"ERROR: {error}")
            return False
        return True

    def _assemble(self, plan):
        try:
            self.message.emit("Joining finished narration parts without running the model…")
            output = assemble_batch(plan, self.available, self.cancel_event.is_set)
        except GenerationCancelled:
            self.message.emit("Join cancelled. Finished WAV parts are still in the batch folder.")
            return
        except Exception as exc:
            self.message.emit(f"ERROR: Could not join the batch: {exc}. Finished WAV parts were kept.")
            return
        # Only discard exact, owned files once the combined audio and metadata both exist.
        for job_id in plan.job_ids:
            path = Path(self.available[job_id])
            try:
                path.unlink()
                path.with_suffix('.json').unlink(missing_ok=True)
            except OSError as exc:
                self.message.emit(f"Could not remove intermediate {path.name}: {exc}")
        self.batch_joined.emit(plan.job_ids, str(output))
