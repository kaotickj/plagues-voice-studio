import numpy as np

from chatterbox_studio.audio_assembly import trim_generated_edge_silence


def test_retains_interior_pause_and_nonzero_audio_sample_for_sample():
    speech = np.full(300, .2, dtype=np.float32)
    natural_pause = np.zeros(1200, dtype=np.float32)
    audio = np.r_[np.zeros(700), speech, natural_pause, speech, np.zeros(2500)]
    expected = np.r_[np.zeros(160), speech, natural_pause, speech, np.zeros(160)]
    np.testing.assert_array_equal(trim_generated_edge_silence(audio, 1000), expected)


def test_preserves_short_edges_and_quiet_but_audible_cues():
    audio = np.r_[np.zeros(490), np.full(700, .008), np.zeros(499)]
    assert trim_generated_edge_silence(audio, 1000).size == audio.size


def test_entirely_quiet_or_short_clip_is_not_changed():
    for n in (30, 10000):
        audio = np.zeros(n, dtype=np.float32)
        assert trim_generated_edge_silence(audio, 1000) is audio


def test_malformed_engine_output_is_left_for_existing_validation():
    audio = np.r_[np.zeros(700), np.nan, np.full(300, .2)]
    assert trim_generated_edge_silence(audio, 1000) is audio
