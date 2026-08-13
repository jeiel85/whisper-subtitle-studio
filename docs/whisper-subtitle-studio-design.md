# Whisper Subtitle Studio
## Release 1.0 개발 착수 설계서

**문서 기준일:** 2026-08-13  
**대상 플랫폼:** Windows 10 / Windows 11 x64 우선  
**개발 언어:** Python 3.11  
**저장소:** GitHub Private Repository  
**프로젝트 패키지명:** `whisper_subtitle`  
**Repository 권장명:** `whisper-subtitle-studio`

---

# 1. 제품 정의

Whisper Subtitle Studio는 영상 또는 오디오 파일을 입력받아 음성을 인식하고, 원문 자막을 생성하며, 선택적으로 한국어 번역 자막까지 생성·검수·편집하는 Local-first Windows 데스크톱 애플리케이션이다.

```text
영상/음성
    ↓
미디어 분석
    ↓
Whisper 음성 인식
    ↓
원문 자막 생성
    ↓
문장/싱크 후처리
    ↓
원문 SRT/VTT/TXT/JSON
    ↓
[선택] 번역 엔진
    ↓
문맥 기반 한국어 번역
    ↓
Glossary + Translation Memory + QA + Reviewer
    ↓
한국어 자막 .kr.srt
```

Release 1.0은 단순 Whisper GUI가 아니라 다음을 모두 제품 범위에 포함한다.

- 파일/폴더/드래그앤드롭 입력
- 하위 폴더 일괄 스캔
- MP4, AVI, MKV, MOV, WMV, WEBM 등 영상 지원
- MP3, WAV, M4A, AAC, FLAC, OGG, OPUS 등 오디오 지원
- 다중 오디오 트랙 탐색 및 선택
- faster-whisper 기반 STT
- openai-whisper 호환 엔진 구조
- Whisper 모델 자동 다운로드 및 관리
- FFmpeg/ffprobe 자동 다운로드 및 관리
- CPU/GPU 자동 진단과 fallback
- 원문 SRT/VTT/TXT/JSON 생성
- 로컬 LLM 기반 한국어 번역
- 외부 OpenAI-compatible 번역 Provider
- 문맥 단위 번역
- Glossary
- Translation Memory
- 번역 QA 및 선택적 Reviewer
- 자막 편집기 및 영상 미리보기
- Queue/Pause/Resume/Cancel/Retry/Crash Recovery
- 설정/로그/진단/최근 작업
- Portable ZIP + Installer
- CI/Test/Release 자동화

# 2. 핵심 제품 원칙

## 2.1 Local First

기본 모드에서 다음 데이터는 외부로 전송하지 않는다.

- 영상
- 음성
- Whisper 인식 결과
- 생성된 자막
- 프로젝트 정보

네트워크는 다음 경우에만 사용한다.

- Whisper 모델 다운로드
- Local LLM 모델 다운로드
- FFmpeg/llama.cpp Runtime 다운로드
- 앱 업데이트 확인
- 사용자가 명시적으로 선택한 Online Translation

외부 번역 사용 시 영상/음성은 업로드하지 않고 번역 대상 텍스트만 Provider로 보낸다.

## 2.2 사용자에게 내부 기술을 노출하지 않는다

일반 사용자는 Python, pip, FFmpeg, CUDA, CTranslate2, llama.cpp, GGUF를 알 필요가 없어야 한다. 고급 설정에서만 내부 엔진/모델/Device 값을 노출한다.

## 2.3 처리 결과는 재현 가능해야 한다

모델 revision, Runtime 버전, 설정값을 Job/Project metadata에 저장한다. Release 배포 모델과 Runtime은 가능한 경우 commit/revision과 SHA-256을 pin한다.

# 3. 언어 및 출력 파일명 정책

내부 한국어 언어 코드는 `ko`를 사용한다. 사용자가 요구한 출력 파일 suffix는 제품 정책으로 `.kr`을 사용한다.

```text
내부 target_language = "ko"
출력 movie.kr.srt
```

```python
LANGUAGE_OUTPUT_SUFFIX = {
    "ko": "kr",
    "en": "en",
    "ja": "ja",
    "zh": "zh",
}
```

예시:

```text
movie.mp4
movie.en.srt   # 영어 원문
movie.kr.srt   # 한국어 번역
```

일본어 영상:

```text
anime.ja.srt
anime.kr.srt
```

한국어 영상:

```text
sermon.kr.srt
```

한국어 음성의 경우 기본적으로 별도의 ko→ko 번역은 수행하지 않는다.

# 4. 기술 스택

| 영역 | 기술 |
|---|---|
| Language | Python 3.11 |
| GUI | PySide6 |
| STT 기본 | faster-whisper |
| STT 호환 | openai-whisper |
| Whisper Runtime | CTranslate2 |
| Media Decode | PyAV |
| Media Tool | managed FFmpeg / ffprobe |
| Local LLM Runtime | llama.cpp / llama-server |
| Local Model Format | GGUF |
| Local 번역 기본 후보 | Qwen 계열 검증 모델 |
| Remote Translation | OpenAI-compatible Provider abstraction |
| Database | SQLite |
| Settings | JSON |
| Validation | Pydantic |
| HTTP | httpx |
| Packaging | PyInstaller onedir |
| Test | pytest |
| Lint | Ruff |
| Type Check | mypy |
| CI/CD | GitHub Actions |

# 5. 시스템 아키텍처

```text
                    ┌─────────────────┐
                    │    PySide6 UI   │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │ Application     │
                    │ Job Controller  │
                    └────────┬────────┘
                             │
             ┌───────────────┼────────────────┐
             │               │                │
       ┌─────▼─────┐   ┌─────▼─────┐   ┌────▼────┐
       │ Media     │   │ Subtitle  │   │ Project │
       │ Domain    │   │ Domain    │   │ Domain  │
       └─────┬─────┘   └─────┬─────┘   └────┬────┘
             │               │               │
       ┌─────▼───────────────────────────────▼─────┐
       │ Infrastructure / Adapters                 │
       │ FFmpeg / Whisper / llama.cpp / SQLite    │
       │ HTTP / Hugging Face / Windows DPAPI      │
       └───────────────────────────────────────────┘
```

Domain은 PySide6, SQLite, faster-whisper, FFmpeg, llama.cpp 같은 외부 Framework를 직접 import하지 않는다.

# 6. Repository 구조

```text
whisper-subtitle-studio/
├─ README.md
├─ LICENSE
├─ THIRD_PARTY_NOTICES.md
├─ CHANGELOG.md
├─ pyproject.toml
├─ requirements.lock
├─ .gitignore
├─ .editorconfig
├─ .python-version
├─ docs/
│  ├─ architecture.md
│  ├─ transcription.md
│  ├─ translation.md
│  ├─ packaging.md
│  ├─ security.md
│  ├─ testing.md
│  └─ release.md
├─ resources/
│  ├─ icons/
│  ├─ ui/
│  ├─ prompts/
│  │  ├─ translate.txt
│  │  └─ review.txt
│  └─ catalog/
│     ├─ whisper_models.json
│     ├─ translation_models.json
│     └─ runtimes.json
├─ src/whisper_subtitle/
│  ├─ __init__.py
│  ├─ __main__.py
│  ├─ application/
│  ├─ domain/
│  ├─ transcription/
│  ├─ translation/
│  ├─ subtitle/
│  ├─ media/
│  ├─ models/
│  ├─ runtime/
│  ├─ jobs/
│  ├─ persistence/
│  ├─ security/
│  ├─ diagnostics/
│  ├─ ui/
│  └─ util/
├─ worker/
│  └─ transcription_worker.py
├─ tests/
│  ├─ unit/
│  ├─ integration/
│  ├─ e2e/
│  ├─ fixtures/
│  └─ golden/
├─ scripts/
│  ├─ bootstrap.ps1
│  ├─ run.ps1
│  ├─ test.ps1
│  ├─ build.ps1
│  └─ release.ps1
├─ packaging/
│  ├─ app.spec
│  ├─ installer/
│  └─ portable/
└─ .github/workflows/
   ├─ ci.yml
   ├─ build.yml
   └─ release.yml
```

# 7. 핵심 Domain 모델

## 7.1 SubtitleSegment

시간은 float second가 아닌 정수 millisecond로 관리한다.

```python
@dataclass(frozen=True)
class SubtitleSegment:
    id: int
    start_ms: int
    end_ms: int
    source_text: str
    language: str
    translated_text: str | None = None
    confidence: float | None = None
    no_speech_probability: float | None = None
    words: tuple["WordTiming", ...] = ()
    flags: frozenset[str] = frozenset()
```

## 7.2 WordTiming

```python
@dataclass(frozen=True)
class WordTiming:
    start_ms: int
    end_ms: int
    word: str
    probability: float | None
```

## 7.3 MediaInfo

```python
@dataclass
class MediaInfo:
    path: Path
    duration_ms: int
    container: str
    audio_streams: list[AudioStream]
    video_streams: list[VideoStream]
```

## 7.4 AudioStream

```python
@dataclass
class AudioStream:
    index: int
    codec: str
    channels: int | None
    sample_rate: int | None
    language: str | None
    title: str | None
    default: bool
```

# 8. Media Scanner

지원 영상 확장자:

```text
.mp4 .avi .mkv .mov .wmv .m4v .webm .ts .mts .m2ts
```

지원 오디오 확장자:

```text
.mp3 .wav .m4a .aac .flac .ogg .opus
```

확장자는 후보 탐색용으로만 사용한다. 최종 미디어 검증은 `ffprobe`로 수행한다.

폴더 입력 옵션:

- 하위 폴더 포함
- 기존 자막 건너뛰기/덮어쓰기/새 이름
- 영상만/오디오 포함
- hidden/system 파일 제외
- symbolic link 처리 정책

# 9. ffprobe Metadata 분석

각 미디어에 대해 다음 정보를 확보한다.

- duration
- container
- video codec/resolution/frame rate
- audio stream 목록
- audio codec/channels/sample rate
- stream language/title/default flag
- 파일 손상 여부

다중 Audio Stream 자동 선택 우선순위:

```text
default flag
→ 사용자가 선택한 언어와 일치
→ first usable audio
```

최종 선택은 사용자가 변경할 수 있다.

# 10. FFmpeg Runtime Manager

faster-whisper의 기본 디코딩은 PyAV로 가능하지만 제품 전체에서는 FFmpeg/ffprobe를 관리한다.

용도:

- ffprobe metadata
- 특정 audio stream 선택
- codec 호환성 보정
- PCM/mono/16kHz 변환
- 오디오 normalize
- preview 지원
- 진단

설치 위치:

```text
%LOCALAPPDATA%\WhisperSubtitleStudio\runtime\ffmpeg\<version>\bin\
```

시스템 PATH는 변경하지 않는다.

# 11. Runtime Catalog

`resources/catalog/runtimes.json`

```json
{
  "ffmpeg": {
    "provider": "gyan",
    "version": "PINNED_VERSION",
    "platform": "windows-x64",
    "archive": "zip",
    "url": "PINNED_URL",
    "sha256": "PINNED_SHA256",
    "required_files": ["ffmpeg.exe", "ffprobe.exe"]
  }
}
```

코드에 최신 URL을 직접 하드코딩하지 않는다.

# 12. 다운로드 및 설치 보안

모든 Runtime/Model 다운로드는 다음 절차를 따른다.

```text
HTTPS
 ↓
.partial/.download 파일
 ↓
size 검사
 ↓
SHA-256 또는 Provider 검증 정보 확인
 ↓
archive validation
 ↓
temp directory extract
 ↓
required file 검사
 ↓
atomic move
 ↓
registry update
```

중단된 파일은 정상 설치로 인식하지 않는다. Range request가 가능한 Provider는 다운로드 resume을 지원한다.

# 13. Whisper Engine

기본 엔진은 `faster-whisper`이다. 호환성을 위해 `openai-whisper` Adapter 인터페이스를 남긴다.

```python
class TranscriptionEngine(ABC):
    @abstractmethod
    def load(self, model: ModelSpec, device: DeviceSpec) -> None:
        ...

    @abstractmethod
    def transcribe(
        self,
        media: MediaSource,
        options: TranscriptionOptions,
        callbacks: TranscriptionCallbacks,
        cancel_token: CancellationToken,
    ) -> TranscriptionResult:
        ...

    @abstractmethod
    def unload(self) -> None:
        ...
```

# 14. Whisper 모델 정책

지원 모델:

```text
tiny
base
small
medium
large-v3
turbo
```

일반 UI는 모델명을 직접 강요하지 않고 다음 프리셋을 제공한다.

```text
빠름
균형
고품질
최고품질
사용자 지정
```

Hardware Profiler가 실제 모델/compute type 추천값을 계산한다.

# 15. Whisper Model Manager

모델 저장 위치:

```text
%LOCALAPPDATA%\WhisperSubtitleStudio\models\whisper\
```

Model Catalog는 다음 정보를 가진다.

```json
{
  "id": "whisper-large-v3",
  "engine": "faster-whisper",
  "provider": "huggingface",
  "repo": "MODEL_REPO",
  "revision": "PINNED_COMMIT_HASH",
  "license": "..."
}
```

Production Catalog에서 `revision=main`에 의존하지 않는다.

# 16. STT 옵션

기본:

```text
language = auto
vad_filter = true
word_timestamps = true
beam_size = validated preset
device = auto
compute_type = auto
```

고급 설정:

- language
- beam size
- VAD
- word timestamps
- temperature/fallback 관련 설정
- initial prompt/hotwords
- compute type
- device

# 17. GPU Hardware Profiler

UI 옵션:

```text
자동
NVIDIA GPU
CPU
```

진단 절차:

```text
GPU 존재 확인
 ↓
VRAM 및 Runtime 확인
 ↓
CTranslate2 초기화
 ↓
짧은 실제 inference self-test
 ├─ PASS → GPU
 └─ FAIL → CPU fallback
```

단순 `torch.cuda.is_available()`만으로 판정하지 않는다.

# 18. Hallucination 및 이상 Segment 감지

Whisper 결과에서 다음 항목을 검사한다.

- 긴 무음에서 텍스트 생성
- 동일 문장 반복
- abnormal compression ratio
- 낮은 confidence
- 높은 no-speech probability와 텍스트 동시 발생
- 비정상적으로 긴 segment
- 같은 문장의 연속 반복

문제 segment는 `needs_review` flag를 부여한다.

# 19. Subtitle Post-processing

```text
Raw Whisper Segment
 ↓
Text normalization
 ↓
Semantic Segmenter
 ↓
Split / Merge
 ↓
Timing normalization
 ↓
Subtitle Formatter
```

STT 엔진과 Formatter를 분리한다.

# 20. Subtitle Formatting Policy

설정 가능한 정책:

- 최대 줄 수
- 최대 한 줄 문자 수
- 최소 표시 시간
- 최대 표시 시간
- 최소 gap
- CPS
- 문장부호 기반 split
- word timestamp 기반 split
- 지나치게 짧은 자막 merge

언어별 기본값을 별도로 관리한다.

# 21. Split/Merge

Split 후보 우선순위:

```text
완결 문장
→ 쉼표/구두점
→ word timestamp
→ 공백
→ 시간 비율
```

Merge 조건:

- 지나치게 짧음
- 인접 gap이 작음
- 병합 결과가 길이/CPS 제한을 넘지 않음
- 의미상 자연스러움

# 22. 출력 Format

Release 1.0:

```text
SRT
VTT
TXT
JSON
```

JSON은 재편집과 Crash Recovery를 위한 lossless project data 용도로도 사용한다.

# 23. Atomic Output Writing

완성되지 않은 자막을 최종 파일처럼 노출하지 않는다.

```text
movie.kr.srt.tmp
 ↓
flush/fsync
 ↓
atomic rename
 ↓
movie.kr.srt
```

# 24. 파일 충돌 정책

```text
ASK
SKIP
OVERWRITE
RENAME
```

Rename 예:

```text
movie.kr.srt
movie.kr.1.srt
movie.kr.2.srt
```

# 25. Translation Architecture

```text
Source Subtitle
     ↓
Context Builder
     ↓
Translation Chunk
     ↓
Glossary Injection
     ↓
Translation Memory Lookup
     ↓
Translation Provider
     ↓
Schema Validation
     ↓
Translation QA
     ↓
Selective Reviewer
     ↓
Korean Subtitle Formatter
     ↓
.kr.srt
```

번역은 Whisper의 `translate` task를 한국어 생성에 사용하지 않고 별도 Translation Engine으로 처리한다.

# 26. Translation Provider Interface

```python
class TranslationProvider(ABC):
    @abstractmethod
    def capabilities(self) -> TranslationCapabilities:
        ...

    @abstractmethod
    async def translate(
        self,
        request: TranslationRequest,
        cancel_token: CancellationToken,
    ) -> TranslationResponse:
        ...

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        ...
```

Providers:

```text
LocalLlamaTranslator
OpenAICompatibleTranslator
CustomHttpTranslator
FutureProvider
```

# 27. Local LLM Runtime

기본 Local Runtime은 llama.cpp/llama-server를 사용한다.

```text
Whisper Subtitle Studio
       │ HTTP localhost
       ▼
127.0.0.1:<dynamic-port>
       │
       ▼
llama-server.exe
       │
       ▼
translation-model.gguf
```

앱 시작 시 항상 실행하지 않고 번역 요청이 있을 때만 `ensure_running()` 한다.

# 28. Local Runtime 보안

- `127.0.0.1`에만 bind
- `0.0.0.0` 금지
- dynamic port 사용
- child process PID 추적
- 앱 종료 시 정상 종료
- orphan process cleanup
- health check 적용

# 29. Local Translation Model 정책

기본 후보는 한국어를 포함한 다국어 instruction/translation 성능이 검증되는 Qwen 계열 GGUF 모델을 사용한다.

중요 원칙:

- 특정 모델을 영구 고정하지 않는다.
- `translation_models.json` Catalog로 교체한다.
- 모델별 license/source/revision/hash를 기록한다.
- Fast/Balanced/Quality profile을 제공한다.
- 실제 한국어 subtitle benchmark를 통과한 모델만 기본 Catalog에 노출한다.

예:

```text
Fast       4B급 quantized
Balanced   8B Q4/Q5급
Quality    8B Q6/Q8 또는 더 큰 모델
```

# 30. Translation 품질 전략

문장 하나씩 독립 번역하지 않는다.

```text
잘못된 방식:
Segment 1 → 번역
Segment 2 → 번역
Segment 3 → 번역
```

대신 앞뒤 Context를 포함한 Chunk 번역을 수행한다.

# 31. Translation Chunk

```python
@dataclass
class TranslationChunk:
    chunk_id: str
    context_before: list[SubtitleSegment]
    segments: list[SubtitleSegment]
    context_after: list[SubtitleSegment]
```

기본 목표:

```text
30~90초
또는 10~30 segments
```

고정 숫자로만 자르지 않고 다음 경계를 우선한다.

- 긴 무음
- 완결 문장
- 대화 흐름
- 화자 변화 추정
- 최대 context limit

`context_before/after`는 의미 파악에만 사용하고 결과 segment로 생성하지 않는다.

# 32. Translation Input/Output Schema

Input:

```json
{
  "source_language": "en",
  "target_language": "ko",
  "style": "natural",
  "segments": [
    {"id": 120, "text": "I thought you said he wasn't coming."},
    {"id": 121, "text": "That's what I thought too."}
  ]
}
```

Output:

```json
{
  "segments": [
    {"id": 120, "translation": "그 사람 안 온다고 하지 않았어?"},
    {"id": 121, "translation": "나도 그렇게 알고 있었어."}
  ]
}
```

LLM은 다음을 수정할 권한이 없다.

- segment id
- start/end time
- 파일명
- source media metadata

# 33. Translation Prompt 원칙

System Prompt 핵심 규칙:

```text
Professional subtitle translator.
Preserve meaning accurately.
Use surrounding context.
Do not add or remove information.
Preserve names, numbers, URLs, code, product names.
Maintain speech level and tone consistently.
Follow glossary.
Keep each segment aligned with its source segment.
Never modify segment IDs.
Return only schema-constrained JSON.
Prefer concise natural Korean suitable for subtitles.
Do not summarize.
```

Prompt는 `resources/prompts`에서 version 관리한다.

# 34. Translation Style Preset

```text
Natural
Faithful
Lecture
Technical
Sermon
Conversation
Custom
```

Technical 예:

- 제품명/API 이름은 번역하지 않음
- 코드/명령 변경 금지
- 일반적으로 통용되는 기술 용어 사용

Sermon 예:

- 문맥에 맞는 존댓말 유지
- 성경 고유명사 표현 일관성 유지
- 사용자 Glossary 우선

# 35. Glossary

Global 및 Project-level Glossary를 지원한다.

```sql
CREATE TABLE glossary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_language TEXT NOT NULL,
    target_language TEXT NOT NULL,
    source_term TEXT NOT NULL,
    target_term TEXT NOT NULL,
    case_sensitive INTEGER DEFAULT 0,
    description TEXT,
    category TEXT,
    enabled INTEGER NOT NULL DEFAULT 1
);
```

예:

```text
grace → 은혜
Holy Spirit → 성령
OpenCode → OpenCode
CTranslate2 → CTranslate2
```

우선순위:

```text
Project Glossary
→ Global Glossary
→ Translation Memory
→ LLM
```

# 36. 자동 용어 후보 추출

프로젝트 생성 후 원문 transcript에서 다음 후보를 추출한다.

- 반복되는 고유명사
- 제품명
- 기술용어
- 대문자 약어
- 인명/지명 후보

사용자가 확인 후 Glossary에 추가한다. 자동 추출 결과를 무조건 확정하지 않는다.

# 37. Translation Memory

SQLite schema:

```sql
CREATE TABLE translation_memory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_language TEXT NOT NULL,
    target_language TEXT NOT NULL,
    source_text TEXT NOT NULL,
    normalized_source TEXT NOT NULL,
    translated_text TEXT NOT NULL,
    context_hash TEXT,
    provider TEXT,
    model TEXT,
    quality_score REAL,
    approved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX idx_tm_lookup
ON translation_memory (
    source_language,
    target_language,
    normalized_source
);
```

v1.0 lookup:

```text
Exact Match
→ Normalized Exact Match
→ Provider Translation
```

Embedding fuzzy match는 확장 지점으로 남기되 1.0 필수 구현으로 강제하지 않는다.

# 38. Translation QA

Rule-based QA를 먼저 실행한다.

검사:

- Segment count 일치
- ID 일치
- 빈 번역
- 누락/중복
- 숫자 보존
- 날짜 보존
- URL 보존
- Email 보존
- 코드/명령 보존
- Glossary 위반
- 원문 그대로 잔존
- 반복 문장
- 설명/주석 추가 의심
- 지나치게 긴 자막

예:

```text
Source: Install Python 3.11 first.
Translation: 먼저 Python을 설치하세요.
QA: NUMBER_MISSING: 3.11
```

# 39. QA Score

```python
@dataclass
class SubtitleQaResult:
    score: float
    issues: list[QaIssue]
```

예시 정책:

```text
100 정상
90 경미한 Warning
70 Glossary mismatch
40 Segment missing
0 invalid response/schema
```

기준치는 설정 가능하다.

# 40. Selective Reviewer

모든 Segment를 2회 LLM 처리하지 않는다.

```text
1차 번역
 ↓
Rule QA
 ├─ 정상 → 확정
 └─ 문제 의심 → Reviewer
```

고품질 모드에서는 사용자가 전체 Reviewer를 선택할 수도 있다.

Reviewer의 목적:

- 원문 의미 보존
- 직역 어색함 완화
- 존댓말/반말 일관성
- 고유명사/숫자 보존
- 불필요한 추가/삭제 방지

# 41. Korean Subtitle Formatter

번역 이후 한국어 자막 가독성 검사를 별도로 수행한다.

- 줄 길이
- 최대 줄 수
- CPS
- 조사/어미를 고려한 줄바꿈
- 문장부호 정리
- 타임스탬프 유지

번역 LLM이 타임스탬프를 생성하거나 수정하지 않는다.

# 42. Remote Translation

설정 필드:

```text
Provider Name
Base URL
API Key
Model
Timeout
Extra Headers(optional)
```

OpenAI-compatible endpoint를 기본 Adapter로 제공한다.

외부 Provider 사용 전 명확히 표시:

```text
번역할 자막 텍스트가 선택한 외부 서비스로 전송됩니다.
영상 및 음성 파일 자체는 전송하지 않습니다.
```

# 43. Secret Storage

API Key를 `settings.json`에 평문 저장하지 않는다.

Windows에서는 DPAPI 기반 SecretStore를 사용한다.

DB/설정에는 secret reference만 저장한다.

```text
secret_id = translation.provider.mykey
```

로그에는 API Key 및 Authorization header를 기록하지 않는다.

# 44. Job Domain

```python
@dataclass
class ProcessingJob:
    id: UUID
    source_path: Path
    state: JobState
    media_info: MediaInfo | None
    transcription: TranscriptionConfig
    translation: TranslationConfig
    progress: JobProgress
    created_at: datetime
    updated_at: datetime
```

# 45. Job State Machine

```text
QUEUED
 ↓
PROBING
 ↓
PREPARING
 ↓
WAITING_MODEL
 ↓
TRANSCRIBING
 ↓
POST_PROCESSING
 ↓
WRITING_SOURCE
 ↓
TRANSLATING
 ↓
TRANSLATION_QA
 ↓
WRITING_TRANSLATION
 ↓
COMPLETED
```

예외/사용자 상태:

```text
PAUSED
INTERRUPTED
FAILED
CANCELLED
```

State transition은 Job Manager 한 곳에서만 수행한다.

# 46. Job Queue 정책

초기 기본은 AI 추론 Job을 1개씩 순차 실행한다. CPU/GPU 자원에 따라 향후 병렬도를 조정할 수 있지만 무조건 병렬 실행하지 않는다.

Queue 기능:

- 순서 변경
- 일시정지
- 전체 중지
- 개별 취소
- 실패 재시도
- 완료 항목 제거
- 같은 파일 중복 추가 방지

# 47. 진행률

Whisper:

```text
현재 처리된 media timestamp / media duration
```

이는 실제 compute progress와 완전히 같지 않으므로 UI에는 `처리 위치` 성격으로 표현한다.

Translation:

```text
translated segment count / total segment count
```

단계별 전체 progress weight는 Application layer에서 계산한다.

# 48. Cancellation

모든 장기 작업 API는 CancellationToken을 받는다.

```python
class CancellationToken:
    def is_cancelled(self) -> bool: ...
    def throw_if_cancelled(self) -> None: ...
```

FFmpeg subprocess, HTTP download, Whisper chunk 처리, Translation chunk 사이에서 cancellation point를 확인한다.

# 49. Pause/Resume

Pause는 안전한 checkpoint 경계에서 수행한다.

- Whisper segment/chunk boundary
- Translation chunk boundary
- Download range boundary

Resume 시 이미 완료된 결과를 재사용한다.

# 50. Crash Recovery 및 Checkpoint

```text
job-cache/<job-id>/
├─ metadata.json
├─ transcript.partial.json
├─ translation.partial.json
└─ state.json
```

앱 재시작 시 실행 중이던 Job은 `INTERRUPTED`로 전환한 뒤 복구 가능한 checkpoint를 분석한다.

완료된 Whisper segment나 Translation chunk는 가능한 한 재사용한다.

# 51. Process Isolation

최종 Release 1.0에서는 무거운 AI Runtime crash가 GUI를 죽이지 않는 구조를 목표로 한다.

Local LLM은 `llama-server.exe` 별도 process.

Whisper는 별도 transcription worker process 사용을 권장한다.

IPC는 단순한 JSON Lines를 기본으로 한다.

```json
{"type":"segment","job_id":"...","segment":{}}
```

# 52. SQLite

```text
%LOCALAPPDATA%\WhisperSubtitleStudio\data\app.db
```

테이블:

```text
jobs
job_events
projects
translation_memory
glossary
recent_files
model_registry
runtime_registry
```

# 53. Job Event Log

```sql
CREATE TABLE job_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    old_state TEXT,
    new_state TEXT,
    payload TEXT,
    created_at TEXT NOT NULL
);
```

Crash/장애 원인 분석과 UI history에 사용한다.

# 54. Project File

프로젝트 파일 확장자:

```text
*.wssproject
```

내용은 versioned JSON.

```json
{
  "schema_version": 1,
  "source": {
    "path": "D:/Videos/movie.mp4",
    "fingerprint": "..."
  },
  "transcription": {
    "language": "en",
    "model": "large-v3"
  },
  "translation": {
    "target_language": "ko",
    "provider": "local"
  }
}
```

# 55. Media Fingerprint

대형 영상에 매번 Full SHA-256을 계산하지 않는다.

기본 fingerprint:

```text
file size
modified time
first N MB hash
last N MB hash
```

사용자가 원할 때 Full Hash 검증을 제공할 수 있다.

# 56. Main Window

```text
┌─────────────────────────────────────────────────────────┐
│ Whisper Subtitle Studio                                 │
├─────────────────────────────────────────────────────────┤
│ File  Edit  View  Tools  Help                           │
├─────────────────────────────────────────────────────────┤
│ [파일 추가] [폴더 추가] [작업 시작] [중지]              │
├─────────────────────────────────────────────────────────┤
│ 작업 Queue                                              │
│ sermon01.mp4  Transcribing  ███████░░ 72%               │
│ lecture02.mkv Queued                                    │
│ movie.avi     Completed                                 │
├─────────────────────────────────────────────────────────┤
│ Whisper     [Auto/large-v3 ▼]                           │
│ Language    [Auto ▼]                                    │
│ Device      [Auto ▼]                                    │
│ ☑ 원문 SRT                                             │
│ ☑ 한국어 번역 .kr.srt                                  │
│ Translation [Local - Balanced ▼]                        │
│                       [자막 생성 시작]                  │
└─────────────────────────────────────────────────────────┘
```

# 57. GUI 입력 UX

지원:

- 파일 선택
- 다중 파일 선택
- 폴더 선택
- Drag & Drop
- 최근 파일/폴더
- Windows Explorer 파일 연결은 선택 기능으로 구현 가능

Folder scan 결과는 작업 시작 전 preview한다.

# 58. Model Manager UI

```text
Whisper Models
large-v3    Installed
medium      Not Installed
small       Installed

Translation Models
Local Balanced 8B  Installed
Local Fast         Not Installed
```

기능:

- Download
- Pause/Resume download
- Delete
- Verify
- Open Folder
- Disk usage 표시
- License/Source/Revision 확인

# 59. Download UI

표시:

```text
파일명/모델명
현재 용량 / 전체 용량
Progress bar
전송속도
남은 데이터
Cancel
Resume 가능 여부
```

시간 ETA는 정확도가 낮을 수 있으므로 선택적으로만 표시한다.

# 60. Subtitle Editor

```text
┌───────────────────────┬─────────────────────────────────┐
│ Video Preview         │ Subtitle Editor                 │
│                       │ Start / End                     │
│                       │ Source                          │
│                       │ Translation                     │
├───────────────────────┴─────────────────────────────────┤
│ Timeline                                                │
├─────────────────────────────────────────────────────────┤
│ # │ Start │ End │ Source │ Translation │ QA            │
└─────────────────────────────────────────────────────────┘
```

# 61. Editor 기능

- Play/Pause
- Seek
- segment 선택
- source text 수정
- translation 수정
- segment split
- segment merge
- start/end timing 수정
- 이전/다음 segment
- 선택 segment 재인식
- 선택 segment 재번역
- 선택 범위 재번역
- Translation Memory 승인
- QA warning 확인
- Undo/Redo
- 저장/다른 이름 저장

# 62. Undo/Redo

Command Pattern 사용:

```text
EditSubtitleCommand
SplitSegmentCommand
MergeSegmentCommand
ChangeTimingCommand
TranslateCommand
```

각 Command는 execute/undo를 구현한다.

# 63. Preview

Qt multimedia를 우선 검토하되 codec 호환성 문제가 있는 경우 FFmpeg 기반 preview fallback 가능성을 열어 둔다.

자막 segment 선택 시 해당 시점으로 seek하고, current segment highlighting을 제공한다.

# 64. Settings

```json
{
  "schemaVersion": 1,
  "transcription": {
    "engine": "faster-whisper",
    "model": "auto",
    "language": "auto",
    "device": "auto",
    "vad": true,
    "wordTimestamps": true
  },
  "subtitle": {
    "formats": ["srt"],
    "sourceLanguageSuffix": true,
    "overwritePolicy": "ask"
  },
  "translation": {
    "enabled": false,
    "targetLanguage": "ko",
    "outputSuffix": "kr",
    "provider": "local",
    "quality": "balanced",
    "reviewMode": "automatic"
  },
  "folder": {
    "recursive": true
  },
  "privacy": {
    "telemetry": false
  }
}
```

Settings schema migration을 반드시 제공한다.

# 65. Logging

기본 로그에 기록하지 않는 것:

- 전체 transcript
- 전체 subtitle text
- API Key
- Authorization header

기록:

- Job ID
- 파일명 또는 필요 시 privacy-safe path
- duration
- model
- device
- 단계별 처리시간
- 오류 code
- exception stack

Full debug log는 사용자 명시 활성화 시만 사용한다.

# 66. Error Model

```python
class AppError(Exception):
    code: ErrorCode
    user_message: str
    technical_message: str
    recoverable: bool
```

주요 Code:

```text
MEDIA_NO_AUDIO
MEDIA_PROBE_FAILED
MODEL_DOWNLOAD_FAILED
MODEL_CHECKSUM_FAILED
FFMPEG_NOT_AVAILABLE
GPU_INIT_FAILED
WHISPER_FAILED
TRANSLATION_INVALID_JSON
TRANSLATION_TIMEOUT
TRANSLATION_QA_FAILED
OUTPUT_PERMISSION_DENIED
DISK_SPACE_LOW
DATABASE_ERROR
```

# 67. 오류 처리 원칙

한 파일이 실패해도 전체 Queue를 중단하지 않는다.

공통 Runtime이 손상된 경우 해당 Runtime을 사용하는 Job만 `WAITING/FAILED` 처리하고 복구 동작을 제안한다.

사용자 메시지와 technical detail을 분리한다.

# 68. Diagnostics

수집 항목:

- CPU / physical cores
- RAM
- GPU / VRAM
- Windows version
- CTranslate2 GPU self-test
- FFmpeg/ffprobe
- llama-server
- Translation model
- disk free space
- database read/write
- app directories permission

`도구 → 시스템 진단` 화면에서 실행한다.

# 69. Diagnostic Export

지원용 ZIP:

```text
diagnostics-YYYYMMDD-HHMM.zip
```

포함:

```text
system.json
runtime.json
app.log
```

기본적으로 영상, 음성, transcript, subtitle, API Key는 포함하지 않는다.

# 70. CLI

GUI와 동일한 Core Application service를 사용한다.

```powershell
WhisperSubtitleStudio.exe transcribe "D:\Videos\movie.mp4"
```

번역:

```powershell
WhisperSubtitleStudio.exe transcribe "D:\Videos\movie.mp4" --translate ko
```

폴더:

```powershell
WhisperSubtitleStudio.exe transcribe "D:\Videos" --recursive --translate ko
```

개발 중:

```powershell
python -m whisper_subtitle transcribe "D:\Videos\sample.mp4"
```

# 71. Core Pipeline Acceptance Point

GUI 구현 전 반드시 다음이 동작해야 한다.

```text
sample.mp4
 ↓
CLI
 ↓
sample.en.srt
```

번역 옵션:

```text
sample.mp4
 ↓
Whisper
 ↓
sample.en.srt
 ↓
Local/Remote Translation
 ↓
sample.kr.srt
```

# 72. Python Bootstrap

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

# 73. pyproject 기본안

```toml
[project]
name = "whisper-subtitle-studio"
version = "0.1.0"
requires-python = ">=3.11,<3.12"

dependencies = [
    "PySide6",
    "faster-whisper",
    "av",
    "huggingface-hub",
    "httpx",
    "pydantic"
]

[project.optional-dependencies]
dev = [
    "pytest",
    "pytest-cov",
    "ruff",
    "mypy"
]
```

초기 환경 검증 후 exact version을 lock한다.

# 74. Dependency Lock

Release CI는 최신 package를 즉석 해결하지 않는다.

```text
pyproject.toml
 ↓
검증된 dependency set
 ↓
requirements.lock
```

Release build는 lock file만 사용한다.

# 75. Unit Test

필수 Unit Test:

- timestamp conversion
- SRT/VTT writer
- filename naming
- collision policy
- segment split/merge
- translation chunk builder
- JSON schema validation
- QA rules
- Glossary lookup
- Translation Memory
- Job State Machine
- settings migration
- checksum
- atomic write
- media fingerprint

# 76. Integration Test

- ffprobe 실제 실행
- FFmpeg conversion
- Whisper inference
- llama.cpp health check
- Local translation request
- SQLite migration
- Model catalog/downloader
- DPAPI SecretStore

# 77. E2E Test

```text
MP4 → source.srt
MP4 → source.srt + kr.srt
Folder → multiple outputs
Multi-audio MKV → selected audio subtitle
Interrupted Job → recovery
```

# 78. Golden Media Test

짧은 검증용 fixture:

```text
English speech 30 sec
Korean speech 30 sec
Japanese speech 30 sec
Silence 30 sec
Noise + speech
Multi audio track
```

개인정보가 포함된 실제 사용자 영상을 Repository에 넣지 않는다.

# 79. Translation Test

LLM 결과는 항상 문자열 exact match를 강요하지 않는다.

Deterministic test 항목:

- segment ID 보존
- segment count 보존
- 숫자 보존
- URL/code 보존
- Glossary 준수
- JSON schema 통과
- 빈 결과 없음

별도의 고정 benchmark set으로 품질 회귀를 관리한다.

# 80. 번역 품질 Benchmark

Release 기본 Local Model 교체 시 다음 항목을 비교한다.

- 영화/일상대화
- 강의
- 개발/기술 영상
- 설교/종교 콘텐츠
- 긴 문맥 의존 문장
- 존댓말/반말 일관성
- 인명/제품명/숫자 보존

자동 score만으로 결정하지 않고 human review sample을 포함한다.

# 81. Fault Injection

반드시 테스트:

- 인터넷 끊김
- model download 50% 실패
- disk full
- corrupted model
- FFmpeg 삭제
- GPU init 실패
- llama-server crash
- invalid JSON
- provider timeout
- source video 삭제
- output permission denied
- app 강제 종료

# 82. Performance Test

표준 길이:

```text
10분
30분
1시간
2시간
```

측정:

- total processing time
- real-time factor
- peak RAM
- peak VRAM
- cache/disk usage
- model load time
- translation time

# 83. Packaging

기본은 PyInstaller `onedir`.

```text
WhisperSubtitleStudio/
├─ WhisperSubtitleStudio.exe
└─ _internal/
```

AI 모델은 실행파일에 넣지 않는다.

# 84. Installer

```text
WhisperSubtitleStudio-1.0.0-Setup.exe
```

Installer 포함:

- app executable
- Python embedded runtime produced by packaging
- Qt/PySide runtime
- CTranslate2/PyAV dependency
- 기본 resources

기본적으로 포함하지 않음:

- Whisper model
- Translation GGUF model
- FFmpeg runtime
- llama.cpp runtime

필요 시 앱이 자동 다운로드한다.

# 85. Portable Distribution

```text
WhisperSubtitleStudio-1.0.0-Portable.zip
```

Portable Mode:

```text
./data
./models
./runtime
./logs
```

사용이 가능하도록 `portable.flag` 또는 launch option으로 판별한다.

# 86. Installed Data Path

```text
%LOCALAPPDATA%\WhisperSubtitleStudio\
├─ config
├─ data
├─ cache
├─ models
├─ runtime
├─ logs
└─ jobs
```

# 87. Update Check

Release 1.0에서 최소한 다음을 제공한다.

- 최신 버전 확인
- Release Notes
- 사용자가 다운로드 페이지/패키지로 이동

자동 self-update는 별도 검증이 필요한 기능이므로 안전한 업데이트 체계가 확보될 때만 활성화한다.

# 88. Git Branch/Commit 전략

과도한 Git Flow는 사용하지 않는다.

```text
main
feature/*
fix/*
```

첫 Commit:

```text
chore: bootstrap project structure
```

이후:

```text
feat: add application paths and settings
feat: add media probing
feat: add ffmpeg runtime manager
feat: add faster-whisper transcription engine
```

# 89. GitHub Actions CI

Pull Request:

```text
ruff
 ↓
mypy
 ↓
pytest
 ↓
integration-lite
```

main:

```text
full test
 ↓
PyInstaller build
 ↓
smoke test
```

# 90. Release Pipeline

Tag `v1.0.0`:

```text
Checkout
 ↓
Locked dependency install
 ↓
Tests
 ↓
PyInstaller build
 ↓
Portable ZIP
 ↓
Installer
 ↓
SHA256SUMS
 ↓
Private GitHub Release
```

Artifacts:

```text
WhisperSubtitleStudio-1.0.0-Setup.exe
WhisperSubtitleStudio-1.0.0-Portable.zip
SHA256SUMS.txt
```

# 91. Third-party License 관리

반드시 추적:

- PySide6/Qt
- faster-whisper
- CTranslate2
- OpenAI Whisper model/code 관련 조건
- FFmpeg binary build
- llama.cpp
- Translation model

Catalog에 각 항목의 다음 정보를 기록한다.

```text
name
source
version/revision
license
sha256
```

배포 전 `THIRD_PARTY_NOTICES.md`를 생성/검증한다.

# 92. 개인정보 및 보안

제품 정책:

```text
No account
No analytics
No telemetry
No ads
No background upload
```

Remote Translation은 opt-in.

다운로드는 HTTPS 및 검증 절차를 사용한다.

Secret은 DPAPI로 보호한다.

진단 ZIP은 민감 텍스트를 기본 제외한다.

# 93. Work Packages

## WP01 Foundation

- Repository
- pyproject
- paths
- logging
- settings
- SQLite
- migrations
- Error Model
- CI skeleton

## WP02 Media

- MediaScanner
- ffprobe
- FFmpeg Runtime Manager
- stream selection
- fingerprint
- conversion

## WP03 Whisper

- Model Catalog
- Model Manager
- faster-whisper adapter
- VAD
- word timestamps
- progress
- hallucination detector
- GPU diagnostics

## WP04 Subtitle Core

- segment domain
- formatter
- split/merge
- SRT/VTT/TXT/JSON
- naming
- atomic output

## WP05 Job System

- Queue
- State Machine
- Worker
- Cancellation
- Pause/Resume
- Checkpoint
- Recovery

## WP06 Translation Runtime

- llama.cpp catalog/runtime
- llama-server lifecycle
- Local Model Manager
- health check
- local provider

## WP07 Translation Pipeline

- Context Builder
- Chunker
- Prompt versioning
- JSON schema
- Glossary
- Translation Memory
- QA
- Reviewer
- Korean Formatter

## WP08 Remote Translation

- OpenAI-compatible provider
- Custom HTTP provider
- DPAPI SecretStore
- network/privacy disclosure
- timeout/retry

## WP09 GUI

- Main Window
- queue view
- file/folder DnD
- settings
- Model Manager
- Download UI
- Diagnostics

## WP10 Editor

- Video preview
- Timeline
- source/translation editor
- split/merge
- timing
- re-transcribe
- re-translate
- Undo/Redo

## WP11 Distribution

- PyInstaller
- installer
- portable
- update check
- license notices

## WP12 Validation

- unit
- integration
- E2E
- fault injection
- benchmark
- clean-PC test

# 94. 실제 구현 순서

```text
01 Repository Skeleton
02 Domain Models
03 Settings + SQLite
04 FFprobe
05 FFmpeg Runtime Manager
06 Media Scanner
07 Whisper Model Manager
08 FasterWhisper Engine
09 Core CLI
10 SRT Pipeline
11 Job Queue
12 Checkpoint / Recovery
13 llama.cpp Runtime
14 Local Translation
15 Translation Context
16 Glossary
17 Translation Memory
18 Translation QA
19 Reviewer
20 Main GUI
21 Model Manager UI
22 Batch Processing
23 Subtitle Editor
24 Remote Providers
25 Diagnostics
26 Packaging
27 Installer
28 E2E
29 Clean PC Test
30 Release 1.0
```

# 95. 첫 개발 완료 기준점

첫 번째 통합 기준점은 GUI가 아니라 CLI이다.

```powershell
python -m whisper_subtitle transcribe "D:\Videos\sample.mp4"
```

결과:

```text
sample.en.srt
```

번역:

```powershell
python -m whisper_subtitle transcribe "D:\Videos\sample.mp4" --translate ko
```

결과:

```text
sample.en.srt
sample.kr.srt
```

# 96. Clean-PC Test

Windows Sandbox 또는 Python/FFmpeg가 없는 별도 Windows 환경에서 검증한다.

검증:

- 설치 가능
- 첫 실행 가능
- 모델 다운로드 가능
- FFmpeg/runtime 자동 준비
- 자막 생성
- 번역 모델 자동 준비
- local translation
- 앱 재시작 후 cache 재사용
- network 없는 상태에서 설치된 모델로 동작

# 97. Release 1.0 Acceptance Criteria

Release 1.0 완료 전 다음 항목을 모두 검증한다.

- Python 미설치 PC 실행
- FFmpeg 미설치 PC 실행
- Whisper 모델 자동 다운로드
- FFmpeg 자동 다운로드/검증
- Local LLM Runtime 자동 다운로드/검증
- Translation 모델 자동 다운로드/검증
- MP4/AVI/MKV/MOV/WMV/WEBM 처리
- 주요 오디오 포맷 처리
- 파일 입력
- 폴더 입력
- recursive scan
- Drag & Drop
- 다중 Audio Stream 선택
- 언어 자동 감지
- 언어 수동 지정
- CPU inference
- NVIDIA GPU inference
- GPU 실패 CPU fallback
- 원문 자막 생성
- SRT/VTT/TXT/JSON
- 원문 언어 suffix
- 한국어 `.kr.srt`
- Local Translation
- Remote Translation
- 문맥 기반 Translation
- Glossary
- Translation Memory
- Translation QA
- Reviewer
- Split/Merge
- Timing Edit
- Subtitle Editor
- Video Preview
- Queue
- Pause/Resume
- Cancel
- Retry
- Crash Recovery
- Model Manager
- Runtime Manager
- Settings
- Diagnostics
- Logging
- Portable ZIP
- Installer
- CI
- E2E Test
- Clean-PC Test

# 98. 하지 않을 설계

다음은 의도적으로 피한다.

- GUI 안에서 Whisper를 직접 호출하는 구조
- 특정 번역 모델에 UI/Domain이 종속되는 구조
- LLM에게 SRT 전체와 timestamp 생성을 맡기는 구조
- 문장 한 줄씩 context 없이 번역
- API Key 평문 저장
- Runtime을 시스템 PATH에 강제 등록
- 모델 revision을 무조건 latest/main으로 사용
- 영상/음성을 외부 Provider로 자동 업로드
- 단일 파일 실패로 Batch 전체 중지

# 99. 확장 지점

Release 1.0 이후에도 Core를 다시 작성하지 않고 다음을 추가할 수 있어야 한다.

- whisper.cpp
- 다른 Local LLM Runtime
- 새로운 GGUF 모델
- 추가 Remote Provider
- 추가 언어 `.ja.srt`, `.es.srt` 등
- speaker diarization
- ASS/SSA
- dual subtitle
- subtitle burn-in
- export DOCX/Markdown
- YouTube URL importer
- watch-folder automation

# 100. 최종 기술 결정

```text
Platform            Windows 10/11 x64
Python              3.11
GUI                 PySide6
ASR                 faster-whisper
ASR Compatibility   openai-whisper adapter
Media               PyAV + managed FFmpeg/ffprobe
Source Subtitle     Whisper original language
Korean Output       .kr.srt
Translation Runtime llama.cpp
Local Translation   Catalog-managed multilingual GGUF model
Remote Translation  OpenAI-compatible abstraction
Translation Quality Context + Glossary + TM + QA + Reviewer
Database            SQLite
Secrets             Windows DPAPI
Runtime Download    Automatic, verified
Model Download      Automatic, version/revision managed
Privacy             Local First
Packaging           PyInstaller onedir
Distribution        Installer + Portable ZIP
Repository          GitHub Private
Target              Release 1.0 Full Product
```

# 101. 제품 완료 정의

이 프로젝트의 목표는 “Whisper를 설치하고 사용할 줄 아는 개발자를 위한 GUI”가 아니다.

최종 목표는 다음이다.

> 일반 사용자가 영상 또는 폴더를 넣고 원하는 자막/번역 옵션을 선택한 뒤 실행하면, 필요한 Runtime과 모델을 프로그램이 자동으로 준비하고, 원문 자막과 실사용 가능한 한국어 번역 자막까지 생성·검수·편집할 수 있는 완성형 데스크톱 자막 제작 도구.

이 문서를 Release 1.0의 구현 기준선(Baseline)으로 사용한다.

---

# 참고 자료

아래 자료는 기술 선택의 1차 확인 출처로 사용한다.

- faster-whisper: https://github.com/SYSTRAN/faster-whisper
- OpenAI Whisper: https://github.com/openai/whisper
- FFmpeg downloads: https://ffmpeg.org/download.html
- Gyan FFmpeg builds: https://www.gyan.dev/ffmpeg/builds/
- llama.cpp server: https://github.com/ggml-org/llama.cpp/tree/master/tools/server
- Qwen official models: https://huggingface.co/Qwen
- Hugging Face Hub download documentation: https://huggingface.co/docs/huggingface_hub/guides/download
- PySide6 deployment: https://doc.qt.io/qtforpython-6/deployment/index.html
- PyInstaller usage: https://pyinstaller.org/en/stable/usage.html
