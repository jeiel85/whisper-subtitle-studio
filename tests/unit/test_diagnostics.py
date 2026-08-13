from whisper_subtitle.diagnostics.system import collect, collect_managed_state


def test_diagnostics_collects_hardware_safe_fields() -> None:
    result = collect()
    assert "physical_memory_bytes" in result
    assert isinstance(result["gpus"], list)
    assert "cuda_device_count" in result["ctranslate2"]


def test_diagnostics_reports_managed_runtime_without_private_content(tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "runtime" / "ffmpeg").mkdir(parents=True)
    (tmp_path / "runtime" / "ffmpeg" / "ffmpeg.exe").write_bytes(b"runtime")
    (tmp_path / "models" / "whisper").mkdir(parents=True)
    (tmp_path / "models" / "whisper" / "model.bin").write_bytes(b"model")
    state = collect_managed_state(tmp_path)
    assert state["ffmpeg_binaries"] == ["runtime\\ffmpeg\\ffmpeg.exe"]
    assert state["whisper_model_cache_bytes"] == 5
