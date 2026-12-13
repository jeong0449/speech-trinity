# Speech Trinity v1.1

<p align="center">
  <img src="Speech_Trinity.png" width="600" alt="Speech Trinity">
</p>

Speech Trinity는 영화, 드라마, 강연 등의 오디오와 대본을 개인 맞춤형 어학 학습 자료로 변환하는 Python 명령행 도구 모음입니다. 시간 정보가 없는 영어 대본으로 시작할 수 있으며, 비음성 구간 축소, 음성과 대본의 정렬, 자막이 포함된 MP4 파일 생성을 지원합니다. 결과 동영상은 기본 15분 단위(조정 가능)로 분할되며, 별도의 학습용 앱 없이 스마트폰이나 PC의 일반 동영상 플레이어에서 재생할 수 있습니다.

영어가 유창한 사람은 이 유틸리티가 필요하지 않겠지요. 그래서 설명문을 저의 모국어인 한국어로 작성했습니다.

**Trim. Align. Split.**

## 실행 결과 (Demo)

영화 *The Jane Austen Book Club* (2007)을 이용하여 생성한 어학 학습용 영상의 일부입니다. 현재 대사와 함께 직전 및 다음 대사가 표시되며, 대사 사이의 간극에서도 자막이 유지됩니다.

본 영상은 소프트웨어의 기능을 설명하기 위한 짧은 시연 자료입니다.

https://github.com/user-attachments/assets/c20c9fb5-3727-4201-97fc-417bb859fc58

## 구성

| 프로그램 | 스크립트 | 역할 |
|---|---|---|
| Speech Trimmer | `dialogue_extract.py` | 비음성 구간 축소 및 선택적 음량 압축 |
| Speech Aligner | `align_text.py` | 영어 대사 텍스트와 오디오의 시간 정렬 |
| Speech Splitter | `speech_splitter.py` | 학습 단위 분할 및 자막 MP4 생성 |

세 도구는 독립적으로 실행할 수 있습니다. 모두 버전 1.1입니다.

## 설치

Python 3.10 이상을 권장합니다. FFmpeg를 설치하고 PATH에 등록합니다. MP4 생성에는 ASS 자막 필터(libass), libx264 및 AAC 인코더를 지원하는 FFmpeg 빌드가 필요합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install torch torchaudio silero-vad numpy transformers rapidfuzz pypdf
# or python -m pip install -r requirements.txt
ffmpeg -version
```

위 명령은 Windows PowerShell 기준입니다. Linux/macOS에서는 `source .venv/bin/activate`로 활성화합니다. PyTorch 설치는 운영체제에 맞는 공식 설치 안내를 참고할 수 있습니다. Aligner는 최초 실행 시 Hugging Face의 `facebook/wav2vec2-base-960h` 모델을 내려받으므로 인터넷 연결이 필요할 수 있습니다.

## 영어 대사 자료의 확보

영화의 대사 자료를 구할 때 다음 용어를 구분할 필요가 있습니다.

| 용어 | 의미 |
|---|---|
| 대사(dialogue) | 등장인물이 실제로 말하는 내용 |
| 각본(screenplay) 또는 대본(script) | 영화 제작을 위한 문서로, 대사뿐 아니라 지문과 장면 설명 등을 포함할 수 있음 |
| 대사 전사문(transcript) | 실제 발화를 문자로 옮긴 자료로, 화자 이름이나 효과음 설명을 포함할 수 있음 |
| 자막(subtitle) | 영상에 맞추어 표시하는 텍스트로, SRT 등의 파일에는 표시 시각도 포함됨 |

각본의 대사는 완성된 영화의 실제 발화와 다를 수 있으며, 전사문이나 자막도 누락 또는 축약이 있을 수 있습니다. Speech Trinity는 시간 정보가 없는 대사 텍스트를 실제 음성과 정렬하는 방식이므로, 실제 발화에 가까운 전사문이 특히 유용합니다.

개발 및 시험에 사용한 자료의 출처는 다음과 같습니다.

- [Scripts.com – The Jane Austen Book Club (2007)](https://www.scripts.com/script/the_jane_austen_book_club_11170): PDF 대사 자료.
- [Scraps from the Loft – Spider-Man: Brand New Day (2026)](https://scrapsfromtheloft.com/movies/spider-man-brand-new-day-transcript/): HTML 대사 전사문.

Speech Aligner는 Scripts.com의 PDF 파일에서 머리말과 페이지 번호 등을 제거할 수 있으며, 일반 텍스트 기반 PDF와 UTF-8 TXT도 지원합니다. v1.1부터는 Scraps from the Loft의 전사문 웹페이지를 저장한 HTML 파일도 직접 사용할 수 있습니다.

### Scraps from the Loft의 HTML 전사문 이용 방법

1. [Scraps from the Loft](https://scrapsfromtheloft.com/)에서 원하는 영화의 전사문 페이지를 엽니다.
2. 웹브라우저에서 `Ctrl + S`를 누르고 저장 형식을 **웹페이지, HTML만**으로 선택합니다.
3. 저장한 `.html` 또는 `.htm` 파일을 Speech Aligner의 입력으로 지정합니다.

별도의 PDF 변환이나 수작업 편집은 필요하지 않습니다. HTML 전처리는 영화 소개와 화자 이름, 효과음 설명 등을 제거하도록 설계되었습니다. 모든 웹사이트의 HTML을 지원하는 범용 파서는 아니며, SRT 파일의 직접 입력은 현재 지원하지 않습니다.

저작권 문제를 고려하여 개발에 사용한 영화 동영상, 음성, PDF 및 HTML 대사 자료와 생성된 학습 자료는 이 저장소에 포함하지 않습니다. 개발에 사용한 영화 동영상은 OBS Studio로 녹화한 MKV 파일입니다. 원본 자료는 각자 적법하게 확보하시기 바랍니다.

## 빠른 시작 (For the impatient)

세 스크립트와 입력 파일이 있는 폴더에서 실행합니다. MKV나 MP4 등의 동영상 파일뿐 아니라 MP3, WAV, M4A 등의 오디오 파일로도 시작할 수 있습니다. 영화의 영상 없이 소리만 녹음해 둔 파일도 사용할 수 있습니다. 아래 예시는 Trimmer와 Aligner의 기본 처리 설정을 사용하며, 음량 압축은 적용하지 않습니다. Splitter에서는 학습용 세로 MP4와 64 kbps 오디오를 명시적으로 선택합니다.

```powershell
python dialogue_extract.py movie.mkv -o dialogue.wav
python align_text.py dialogue.wav script.pdf -o labels.txt
python speech_splitter.py dialogue.wav --labels labels.txt --format mp4 --portrait --bitrate 64k
```

결과는 기본적으로 `dialogue_split` 폴더에 저장됩니다. PDF 대신 UTF-8 TXT 또는 Scraps from the Loft에서 저장한 HTML 전사문도 사용할 수 있습니다. TXT는 한 줄에 한 대사를 권장합니다.

## 1. Speech Trimmer

[Silero VAD](https://github.com/snakers4/silero-vad)로 음성 구간을 검출하고 긴 비음성 구간을 줄입니다. 기본적으로 원래 배경음 일부를 남겨 크로스페이드로 연결합니다. 첫 음성 이전과 마지막 음성 이후의 구간은 제거됩니다. 출력은 16 kHz, 모노, 16비트 PCM WAV입니다.

```powershell
python dialogue_extract.py movie.mkv -o dialogue.wav -t 0.6 --min-silence 300 --pad 100 --max-gap 400
```

위 예시는 대사 중심의 적극적인 축소 설정이며 기본값은 아닙니다.

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `-o`, `--output` | 입력명_dialogue.wav | 출력 WAV |
| `-t`, `--threshold` | 0.5 | 음성 검출 임계값 |
| `--min-speech` | 150 ms | 최소 음성 길이 |
| `--min-silence` | 500 ms | 최소 비음성 길이 |
| `--pad` | 200 ms | 음성 앞뒤 보호 구간 |
| `--max-gap` | 800 ms | 유지할 최대 대사 간격 |
| `--gap-mode` | ambient | 배경음 유지 또는 silence(디지털 무음) |
| `--crossfade` | 20 ms | 배경음 연결 길이 |
| `-f`, `--force` | 꺼짐 | 출력 덮어쓰기 |
| `--refresh-cache` | 꺼짐 | VAD 재검출 |
| `--compress [light/normal/strong]` | 꺼짐 | 선택적 다이내믹 레인지 압축 |

### 다이내믹 레인지 압축 (v1.1)

영화나 드라마의 음원은 구간별 음량 편차가 큰 경우가 많습니다. 작은 대사를 듣기 위해 재생 음량을 높이면 큰 소리가 지나치게 크게 들릴 수 있습니다. v1.1에서는 이러한 음량 편차를 줄이기 위한 선택적 다이내믹 레인지 압축(dynamic range compression) 기능을 도입하였습니다.

FFmpeg의 `acompressor`와 `alimiter` 필터를 이용하며, 세 가지 프리셋을 제공합니다.

| 파라미터 | light | normal | strong |
|---|---:|---:|---:|
| Threshold | -15 dB | -20 dB | -25 dB |
| Ratio | 2:1 | 3:1 | 5:1 |
| Attack | 10 ms | 10 ms | 5 ms |
| Release | 150 ms | 150 ms | 200 ms |
| Make-up gain | +3 dB | +6 dB | +9 dB |
| Limiter | -1 dB | -1 dB | -1 dB |

- `light`: 원본의 자연스러운 음량 변화를 최대한 유지합니다.
- `normal`: 일반적인 어학 학습에 적합한 수준으로 음량 편차를 줄입니다.
- `strong`: 이동 중이나 주변 소음이 있는 환경에서의 청취에 적합합니다.

```powershell
python dialogue_extract.py movie.mkv -o uncompressed.wav
python dialogue_extract.py movie.mkv -o light.wav --compress light
python dialogue_extract.py movie.mkv -o normal.wav --compress
python dialogue_extract.py movie.mkv -o strong.wav --compress strong
```

`--compress`만 지정하면 `normal` 프리셋이 적용됩니다. 이 옵션을 생략하면 기존 버전과 동일하게 음량 보정 없이 처리합니다.

<p align="center">
  <img src="compression_comparison.png" width="600" alt="Dynamic range compression comparison">
</p>

*위에서부터 미처리, light, normal, strong을 적용한 동일 음원의 파형 비교.*

컴프레션은 음성 검출 및 비음성 구간 축소가 완료된 후에 적용됩니다. 따라서 컴프레션 설정은 VAD 검출 결과에 영향을 미치지 않으며, 기존 VAD 캐시를 재사용할 수 있습니다. 또한 출력 음원의 샘플 수와 시간축을 유지하므로 Speech Aligner 및 Speech Splitter와의 호환성이 보장됩니다.

별도의 Python 패키지를 추가로 설치할 필요는 없습니다.

## 2. Speech Aligner

[Wav2Vec2](https://huggingface.co/docs/transformers/model_doc/wav2vec2) 음성 인식 결과와 영어 대본을 단어 단위 편집 거리로 비교합니다. 국소 유사도 정렬과 CTC 복구를 수행하고, 남은 미정렬 문장은 가능한 경우 시간 보간으로 배치합니다. 보간된 문장은 `[EST]`로 표시합니다. 이는 실제 발화가 확인되었다는 뜻이 아닙니다.

```powershell
python align_text.py dialogue.wav script.txt -o labels.txt
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `-o`, `--output` | 오디오명_labels.txt | TSV 시간 라벨 |
| `--min-coverage` | 0.3 | 기본 단어 일치 비율 |
| `--fuzzy` | 0.8 | 국소 철자 유사도 |
| `--no-recovery` | 꺼짐 | 국소 복구 및 CTC 복구 비활성화 |
| `--no-ctc` | 꺼짐 | CTC 복구 비활성화 |
| `--ctc-confidence` | 0.45 | CTC 문자 확률 기준 |
| `--max-local-seconds` | 20초 | CTC 복구 대상 최대 간격 |
| `--no-interpolation` | 꺼짐 | 추정 정렬 비활성화 |
| `--min-est-seconds` | 0.25초 | 추정 문장 최소 시간 |
| `--threads` | 4 | CPU 스레드 수 |
| `--cache` | 오디오명_ctc_words.json | 인식 캐시 경로 |
| `--refresh-cache` | 꺼짐 | 음향 분석 재실행 |
| `--extract-only` | 꺼짐 | 정리된 대본만 추출 |

### HTML 전사문 전처리 (v1.1)

Scraps from the Loft에서 저장한 HTML 및 HTM 파일의 본문을 추출하고 화자 이름과 비음성 설명을 제거하여 기존 정렬 엔진에 전달합니다. 이탤릭체로 표시된 대사와 노래 가사는 보존하도록 설계되었습니다. Python 표준 라이브러리의 `html.parser`를 이용하므로 추가 패키지는 필요하지 않습니다. 기존 PDF 및 TXT 처리, 정렬 알고리즘과 캐시 형식은 유지합니다.

```powershell
python align_text.py dialogue.wav transcript.html -o labels.txt
```

PDF는 텍스트 추출이 가능한 파일이어야 합니다. 스캔 PDF OCR은 지원하지 않습니다. 대사 텍스트 추출만 할 때도 명령 형식상 오디오 인자가 필요하지만, 실제 오디오 파일은 없어도 됩니다.

```powershell
python align_text.py dialogue.wav script.pdf --extract-only -o script_clean.txt
python align_text.py dialogue.wav transcript.html --extract-only -o transcript_clean.txt
```

라벨은 시작 시각(초), 종료 시각(초), 대사를 탭으로 구분한 UTF-8 텍스트입니다. Audacity에서도 가져올 수 있지만, 주된 용도는 Splitter 입력과 정렬 검증·교정입니다. 인식 단어, 미정렬 문장, 복구 및 추정 정렬 보고서도 생성됩니다. Aligner는 기존 출력 파일을 덮어쓸 수 있으므로 주의합니다.

## 3. Speech Splitter

기본 15분을 목표로 음성이 없는 지점에서 분할합니다. 안전한 분할점이 없으면 분량이 길어질 수 있습니다. `--hard-cut`을 지정할 경우 음성 중간에서도 분할할 수 있습니다.

v1.1부터는 라벨 파일이 제공되면 첫 번째 정렬 대사 이전의 오프닝과 마지막 정렬 대사 이후의 엔딩을 자동으로 제거합니다. 절단 위치를 결정할 때 추정 정렬된 대사(`[EST]`)는 제외하며, 첫 대사와 마지막 대사의 전후에 기본 1초의 여유 시간을 둡니다. 분할 위치와 자막의 타임스탬프는 자동으로 보정됩니다.

기존 VAD 캐시를 그대로 활용하므로 추가적인 음성 인식이나 VAD 분석은 필요하지 않습니다.

```powershell
python speech_splitter.py dialogue.wav --labels labels.txt --format mp4 --context 1
```

오프닝 및 엔딩 제거와 관련된 옵션은 다음과 같습니다.

| 옵션 | 설명 |
|---|---|
| `--no-trim-intro` | 오프닝을 제거하지 않음 |
| `--no-trim-outro` | 엔딩을 제거하지 않음 |
| `--edge-pad` | 첫 대사와 마지막 대사 전후의 여유 시간(초, 기본값 1.0) |

라벨 파일을 지정하지 않으면 오프닝과 엔딩을 제거하지 않고 기존 방식대로 분할합니다. `--dry-run`을 이용하면 실제 파일을 생성하지 않고 제거 범위와 분할 계획을 확인할 수 있습니다.

제거된 구간 및 영향을 받은 라벨에 관한 정보는 `split_report.txt`에 기록됩니다.

### MP4 학습 화면

- 검은 배경에 현재 대사는 흰색, 앞뒤 대사는 회색으로 표시합니다.
- 추정 정렬된 현재 대사는 연한 노란색으로 표시합니다.
- 대사 사이의 간극에도 직전 자막 화면을 유지합니다. 첫 자막 이전은 검은 화면이며 마지막 자막은 분할 영상 끝까지 유지합니다.
- `--context 0`: 현재 대사만, `--context 1`: 이전·현재·다음(기본), `--context 2`: 앞뒤 두 대사씩 총 다섯 대사.
- 긴 대사는 줄바꿈과 글자 크기 축소로 표시합니다. 앞뒤 문맥은 해당 분할 파일 내부로 제한됩니다.
- 자막은 영상에 직접 입혀지며, 원본 영상 화면은 포함하지 않습니다.

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `-m`, `--minutes` | 15분 | 목표 분량 |
| `--search` | 60초 | 초기 분할점 탐색 반경 |
| `--max-search` | 180초 | 확장 탐색 반경 |
| `--min-silence` | 200 ms | 최소 비음성 간격 |
| `--min-tail` | 5분 | 마지막 분량의 목표 최솟값(목표 분량보다 작아야 함) |
| `-t`, `--threshold` | 0.5 | 자체 VAD 임계값 |
| `--min-speech` | 100 ms | 자체 VAD 최소 음성 |
| `--pad` | 50 ms | 자체 VAD 보호 구간 |
| `--threads` | 1 | CPU 스레드 |
| `--fade` | 20 ms | 분할 경계 페이드 |
| `--bitrate` | 128k | MP3/AAC 오디오 비트레이트 |
| `--format` | wav | wav, mp3, flac, mp4 |
| `--portrait` | 꺼짐 | 세로 720×1280(기본 가로 1280×720) |
| `--font-size` | 42 | 현재 자막 글자 크기(12–100) |
| `--context` | 1 | 앞뒤 자막 개수(0–2) |
| `--hide-est` | 꺼짐 | MP4에서 추정 자막 제외 |
| `--labels` | 없음 | TSV 라벨(MP4 생성 시 필수) |
| `-o`, `--output-dir` | 입력명_split | 출력 폴더 |
| `--prefix` | 입력 파일 stem | 출력 파일명 접두어 |
| `--vad-cache` | 자동 | 명시적 VAD 캐시 |
| `--own-vad` | 꺼짐 | Trimmer 매핑 캐시 대신 자체 검출 |
| `--refresh-cache` | 꺼짐 | VAD 재검출 |
| `--hard-cut` | 꺼짐 | 강제 분할 허용 |
| `--dry-run` | 꺼짐 | 분할 계획만 출력(캐시 생성 가능) |
| `--verbose` | 꺼짐 | 상세 분할 및 라벨 정보 |
| `-f`, `--force` | 꺼짐 | 출력 덮어쓰기 |

오디오만 분할할 수도 있습니다.

```powershell
python speech_splitter.py dialogue.wav --format mp3 --bitrate 64k
python speech_splitter.py dialogue.wav --labels labels.txt --dry-run
```

## 캐시와 출력 관리

Trimmer는 원본 및 편집 WAV의 `.vad.json` 캐시를 저장합니다. Splitter는 편집된 오디오의 시간축으로 매핑된 VAD 캐시를 재사용할 수 있습니다. 캐시는 입력 파일 해시와 설정을 확인합니다. Aligner는 단어 인식 JSON 및 국소 CTC NPZ 캐시를 사용합니다. 자막 표시 설정만 변경할 때에는 Trimmer와 Aligner를 다시 실행할 필요가 없습니다. 기존 출력이 있으면 Splitter에서 `--force`를 지정하거나 다른 출력 폴더를 사용합니다.

## 공통 도움말

```powershell
python dialogue_extract.py --help
python align_text.py --help
python speech_splitter.py --help
python dialogue_extract.py --version
python align_text.py --version
python speech_splitter.py --version
```

`-h`와 `-v`도 지원합니다. 도움말은 영어로 통일되어 있으며 프로그램명, 버전, 인자, 기본값 및 실행 예시를 제공합니다.

## 제한 사항 및 이용 시 주의

- Aligner는 영어 모델을 사용하며, 대본과 실제 발화가 크게 다르면 정렬 오류가 발생할 수 있습니다. 배치된 라벨의 비율은 정렬 정확도와 같지 않습니다.
- VAD가 음성을 놓치거나 배경음을 음성으로 판단할 수 있습니다.
- MP4는 자막이 고정된 영상이므로 자막 검색이나 문장 단위 이동 기능은 별도로 제공하지 않습니다.
- 원본 오디오 및 대본에 대한 이용 권한을 확인하십시오. 저작권이 있는 영화, 대본 및 변환 결과물을 허락 없이 배포하지 마십시오. 이 도구는 DRM 해제나 스트리밍 서비스 녹화 기능을 제공하지 않습니다.
- 소스 코드의 배포 라이선스는 저장소 소유자가 별도로 결정해야 합니다. 사용 모델 및 라이브러리의 라이선스도 각각 적용됩니다.

## 버전 변경 내역

### v1.1

- Speech Trimmer: 선택적 다이내믹 레인지 압축(light, normal, strong).
- Speech Aligner: Scraps from the Loft의 HTML/HTM 전사문 직접 입력 및 전처리.
- Speech Splitter: 정렬 라벨을 이용한 오프닝과 엔딩 자동 제거.

### v1.0

세 프로그램의 버전 표기와 명령행 도움말을 통일한 배포본입니다. 기존 처리 알고리즘, 옵션 기본값, 캐시 스키마 및 자막 표시 동작은 유지합니다.

## 개발 배경 및 유사 프로젝트

Speech Trinity는 개인적인 영어 학습의 필요에서 출발하여 생성형 AI(ChatGPT)의 도움을 받아 개발한 프로젝트(AI-assisted development)입니다. 흥미롭게도 비슷한 기능을 제공하는 소프트웨어가 이미 있는지 검색하기도 전에 개발을 시작하였습니다. 바퀴가 어디에 있는지 찾는 것보다 바퀴를 다시 만드는 것이 더 빠르고 저렴할 수도 있는 시대가 된 것입니다.

개발을 마친 뒤 조사해 보니 유사한 목적을 가진 프로젝트가 이미 존재하고 있었습니다.

- [subs2cia](https://github.com/dxing97/subs2cia): 기존 자막을 이용하여 대사 중심으로 압축된 오디오 및 영상을 생성하는 도구.
- [subs2srs](https://subs2srs.sourceforge.net/): 영화나 드라마의 자막과 음성을 이용하여 Anki 등의 반복 학습용 자료를 생성하는 도구.
- [Language Reactor](https://www.languagereactor.com/): 영상과 자막을 활용한 외국어 학습 도구.

관련 소프트웨어에 대한 보다 상세한 조사 내용은
[관련 소프트웨어와 Speech Trinity의 위치](RELATED_SOFTWARE.md)를 참고하기 바랍니다.

Speech Trinity는 시간 정보가 없는 영어 대본으로부터 시작할 수 있다는 점, 음성 검출을 기반으로 비음성 구간을 축소한다는 점, 그리고 앞뒤 대사를 함께 표시하는 MP4 파일을 생성하여 전용 플레이어 없이 학습할 수 있다는 점에 중점을 두었습니다.

이 프로젝트의 목적은 기존 소프트웨어보다 우수하거나 독창적인 기술을 개발하는 데 있지 않습니다. 개인의 필요에 꼭 맞는 소프트웨어를 AI의 도움으로 얼마나 쉽고 빠르게 만들 수 있는지를 경험하고, 그 결과를 다른 사람들과 공유하는 데 의의가 있습니다.

## 전체 실행 사례: Spider-Man: Brand New Day (2026)

앞의 빠른 시작 예시와 달리, 이번에는 대사 중심의 적극적인 트리밍을 적용합니다. 음성 검출 임계값을 높이고, 최소 비음성 길이와 음성 앞뒤 보호 구간 및 최대 대사 간격을 줄였습니다. 또한 음량 편차를 줄이기 위해 `normal` 컴프레션을 선택했습니다. Aligner의 정렬 옵션은 기본값을 유지합니다.

입력 파일은 다음 두 가지입니다.

- `Spider-Man Brand New Day (2026).mkv`
- `Spider-Man_ Brand New Day (2026) Transcript.html`

```powershell
python dialogue_extract.py "Spider-Man Brand New Day (2026).mkv" -o dialogue.wav -t 0.6 --min-silence 300 --pad 100 --max-gap 400 --compress normal
python align_text.py dialogue.wav "Spider-Man_ Brand New Day (2026) Transcript.html" -o labels.txt
python speech_splitter.py dialogue.wav --labels labels.txt --format mp4 --portrait --bitrate 64k --context 1
```

| Trimmer 설정 | 기본값 | 이번 사례 |
|---|---:|---:|
| 음성 검출 임계값 | 0.5 | 0.6 |
| 최소 비음성 길이 | 500 ms | 300 ms |
| 음성 앞뒤 보호 구간 | 200 ms | 100 ms |
| 최대 대사 간격 | 800 ms | 400 ms |
| 다이내믹 레인지 압축 | 없음 | normal |

실제 Trimmer 및 Aligner 실행 결과는 다음과 같습니다.

| 항목 | 결과 |
|---|---:|
| 원본 재생 시간 | 135.8분 |
| 편집 후 음원 | 61.5분 (45.3%) |
| HTML에서 추출한 대사 | 1,685행 |
| 정확 단어 일치율 | 55.2% |
| 음성 근거 기반 정렬 | 1,046행 (62.1%) |
| 시간 보간 | 612행 (36.3%) |
| 최종 라벨 생성 | 1,658행 (98.4%) |
| 미정렬 | 27행 |
| Trimmer 처리 시간 | 140.7초 |
| Aligner 처리 시간 | 932.0초 |

최종 라벨 생성률은 실제 정렬 정확도를 의미하지 않습니다. 적극적인 트리밍으로 일부 대사가 제거될 가능성도 있으므로 결과를 청취하여 확인하는 것이 좋습니다. 위 수치는 Trimmer와 Aligner의 실제 실행 로그이며 Splitter의 실행 시간은 포함하지 않습니다. 마지막 명령으로 학습용 세로 MP4 파일을 기본 15분 단위로 생성할 수 있습니다.


### 미정렬 대사의 검토

Speech Aligner가 생성하는 `labels_unmatched.txt`에는 최종적으로 시간 정보를 부여하지 못한 대사와 그 사유가 기록됩니다. 이번 사례에서는 전체 1,685개 대사 중 27개(1.6%)가 미정렬 상태로 남았습니다.

실제 `labels_unmatched.txt`의 내용은 다음과 같습니다. 각 행은 정확 단어 일치 비율, 미정렬 사유 및 대사를 탭으로 구분하여 기록한 것입니다.

```text
0%	low word coverage	But maybe someone.
0%	low word coverage	Okay.
0%	low word coverage	Okay, well, bye, someone.
0%	low word coverage	What? MJ: Bye. We’re done.
0%	low word coverage	No! MJ: Yeah, we’re done.
20%	low word coverage	Mmm, I don’t know, man.
0%	low word coverage	Whoo!
0%	low word coverage	Awoo!
0%	low word coverage	Whoa!
25%	low word coverage	I got you, Spidey!
17%	low word coverage	No, no. I don’t need your…
0%	low word coverage	Whoa.
0%	low word coverage	Hey! Heads up!
0%	low word coverage	You okay, kid? Yeah, you’re okay.
0%	low word coverage	See ya later.
0%	low word coverage	Hey.
0%	low word coverage	Alert.
0%	low word coverage	Senses are overloaded.
0%	low word coverage	Alert. Alert. Senses are overloaded. Alert.
0%	low word coverage	What the hell was that?
0%	low word coverage	Her frequencies are evolving.
0%	low word coverage	Get inside.
0%	low word coverage	Wait for me!
0%	low word coverage	What…
0%	low word coverage	Go ahead.
0%	low word coverage	Hey.
0%	low word coverage	Hey.
```

미정렬 대사에는 짧은 감탄사, 인사말, 반복되는 표현 등이 상당수 포함되어 있습니다. 이들 대사가 최종 학습 자료의 자막에서 누락되더라도 영어 학습이라는 본래의 목적을 달성하는 데 큰 지장은 없을 것으로 판단하였습니다. 다만 일부 화자 표시가 대사 중간에 남아 있는 등 HTML 전처리 기능에는 여전히 개선의 여지가 있습니다.

미정렬의 원인은 음성 검출 과정에서의 대사 누락, 배경음이나 효과음에 의한 음성 인식 성능 저하, 전사문과 실제 발화의 불일치 등 다양할 수 있습니다. 이번 사례에서는 개별 미정렬 대사의 원인까지 조사하지는 않았습니다.

Speech Trinity의 개발 목적은 영화의 모든 대사를 완벽하게 정렬하는 것이 아니라, 적은 노력으로 실용적인 어학 학습 자료를 만드는 데 있습니다. 따라서 미정렬 대사의 수를 무조건 줄이는 것보다는 생성된 학습 자료의 실용성을 기준으로 성능을 평가하는 것이 바람직합니다.

이번 사례에서 음원 편집과 대사 정렬에 소요된 시간은 일반적인 개인용 컴퓨터(CPU 사용)를 기준으로 약 18분이었습니다. 처리 시간에 대한 부담이 크지 않으므로 최종 학습용 MP4 파일의 품질에 만족한다면 중간 산출물과 캐시 파일을 반드시 보관할 필요는 없습니다. 원본 음원과 전사문이 있다면 필요할 때 학습 자료를 다시 생성할 수 있습니다.

모든 대사를 완벽하게 정렬하는 것보다는 적은 시간과 노력으로 충분히 실용적인 학습 자료를 얻는 것이 Speech Trinity의 개발 목적입니다.

