param([switch]$Coverage)
if ($Coverage) { python -m pytest --cov=whisper_subtitle } else { python -m pytest }
