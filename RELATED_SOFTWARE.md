# 관련 소프트웨어와 Speech Trinity의 위치

Speech Trinity와 관련된 기존 소프트웨어를 기능과 개발 목적에 따라 정리하였다.

## 1. 영화·드라마를 이용한 어학 학습 자료 생성

| 소프트웨어 | 주요 기능 |
|---|---|
| [subs2cia](https://github.com/dxing97/subs2cia) | 자막의 시간 정보를 이용하여 대사 중심의 압축된 오디오·영상 생성 |
| [subs2srs](https://subs2srs.sourceforge.net/) | 영화 자막, 음성, 화면을 이용하여 Anki 등의 반복 학습 자료 생성 |
| [subs2cia-remake](https://github.com/benjaminhottell/subs2cia-remake) | subs2cia를 부분적으로 재구현한 대사 중심 오디오 생성 도구 |

이 중 subs2cia는 Speech Trinity와 개발 목적이 특히 유사하다. 다만 기본적으로 시간 정보가 있는 자막을 입력으로 사용한다는 차이가 있다.

## 2. 음성과 기존 대본의 정렬(Forced Alignment)

| 소프트웨어 | 주요 기능 |
|---|---|
| [aeneas](https://github.com/readbeyond/aeneas) | 기존 텍스트와 음성의 자동 정렬. 문장·단어·문단 단위 지원 |
| [Montreal Forced Aligner](https://github.com/MontrealCorpusTools/Montreal-Forced-Aligner) | 음성학 연구 등에 활용되는 단어·음소 단위 정렬 |
| [WhisperX](https://github.com/m-bain/whisperX) | Whisper 기반 음성 인식과 정밀한 단어 단위 시간 정보 생성 |
| [stable-ts](https://github.com/jianfch/stable-ts) | Whisper 기반 시간 정보 개선 및 기존 텍스트와 음성의 정렬 |
| [text-to-timestamps](https://github.com/samuelbradshaw/text-to-timestamps) | 여러 음성 인식 및 정렬 엔진을 활용한 시간 정보 생성 |

이러한 도구들은 음성학 연구, 음성 데이터셋 구축, 오디오북 제작 등에도 활용된다. 대본과 실제 음성의 내용이 불일치하면 정렬 오류가 발생할 수 있다.

## 3. 무음 및 비음성 구간 제거

| 소프트웨어 | 주요 기능 |
|---|---|
| [Auto-Editor](https://auto-editor.com/) | 음량이나 영상 움직임 등을 기준으로 자동 편집 |
| [Video Editor](https://github.com/ifahimkhan/Video-Editor) | Silero VAD 기반 비음성 구간 제거 및 GUI 편집 |
| [Audacity](https://www.audacityteam.org/) | Truncate Silence 기능을 이용한 무음 구간 축소 |
| [FFmpeg](https://ffmpeg.org/) | silenceremove 필터를 이용한 무음 구간 제거 |

음량을 기준으로 무음을 제거하는 것과 음성 검출(VAD)을 이용하여 사람의 발화 여부를 판단하는 것은 기술적으로 차이가 있다. 영화에는 대사가 없는 장면에서도 배경 음악이나 효과음이 존재하므로 후자가 더욱 적합할 수 있다.

### Silero VAD — Speech Trinity에서 사용하는 음성 검출 모델

[Silero VAD](https://github.com/snakers4/silero-vad)는 사전 학습된 딥러닝 기반의 음성 활동 검출(Voice Activity Detection, VAD) 모델이다. 단순히 소리의 크기를 기준으로 무음 구간을 판단하는 것이 아니라, 오디오 신호에 사람의 발화가 포함되어 있는지를 확률적으로 판단한다.

주요 특징은 다음과 같다.

- 약 2 MB 크기의 경량 JIT 모델
- GPU 없이 CPU만으로도 빠른 처리 가능
- 8 kHz 및 16 kHz 샘플링 주파수 지원
- 다양한 언어와 배경 소음 환경에서 사용 가능
- PyTorch 및 ONNX 지원
- MIT 라이선스로 공개

Speech Trinity에서는 Silero VAD를 다음 두 가지 목적으로 활용한다.

- **Speech Trimmer:** 발화 구간을 검출하여 대사가 없는 구간을 축소한다. 배경 음악이나 효과음이 존재하는 영화에서도 단순한 무음 검출보다 유용하다.
- **Speech Splitter:** 발화 도중에 오디오가 잘리지 않도록 적절한 분할 지점을 찾는다. Speech Trimmer에서 생성한 VAD 캐시를 재활용하여 중복 연산을 줄일 수 있다.

Silero VAD는 사람이 말을 하고 있는지를 판단하는 모델이지, 무슨 말을 하고 있는지를 알아내는 음성 인식 모델은 아니다. Speech Trinity에서 음성 인식과 대본 정렬에는 별도의 Wav2Vec2 모델을 사용한다.

## 4. 자막 기반 외국어 학습 소프트웨어

| 소프트웨어 | 주요 기능 |
|---|---|
| [Language Reactor](https://www.languagereactor.com/) | Netflix·YouTube 등을 이용한 자막 기반 외국어 학습 |
| [Knowclip](https://www.knowclip.com/) | 영상에서 대사 중심의 학습 카드 제작 |
| [movies2anki](https://ankiweb.net/shared/info/939347702) | 영화와 자막을 이용한 Anki 학습 자료 생성 |

이러한 도구들은 학습 인터페이스나 반복 학습 기능에 중점을 두고 있다.

## 5. Speech Trinity의 위치

```mermaid
flowchart TD
    A["원본 오디오 + 시간 정보 없는 대본"] --> T
    subgraph ST[Speech Trinity]
        direction LR
        T["Trim<br/>비음성 구간 축소"] --> L["Align<br/>음성·대본 정렬"] --> S["Split<br/>분할·영상 생성"]
    end
    S --> V["문맥 자막과 음성으로 구성된 휴대용 MP4"]
    style T fill:#dbeafe,stroke:#3276bc,color:#172554
    style L fill:#dcfce7,stroke:#27966c,color:#14532d
    style S fill:#f3e8ff,stroke:#8755bd,color:#581c87
```

최종 MP4의 문맥 자막 표시 예시(개념도):

```mermaid
flowchart TD
    subgraph Screen["MP4 화면"]
        direction TB
        P["What are you reading?"] ~~~ C["It's a novel by Jane Austen."] ~~~ N["I've always loved her books."]
    end
    style Screen fill:#171717,stroke:#666,color:#fff
    style P fill:#171717,stroke:#171717,color:#aaa
    style C fill:#171717,stroke:#171717,color:#fff
    style N fill:#171717,stroke:#171717,color:#aaa
```

*이전·현재·다음 대사를 함께 표시하는 개념도. 실제 MP4에는 음성이 포함되며, 대사 사이의 간극에도 직전 화면이 유지된다.*

Speech Trinity의 특징은 다음 기능들의 조합에 있다.

- 시간 정보가 없는 대본 PDF 또는 TXT에서 출발
- VAD 기반 비음성 구간 축소
- 불완전한 대본의 정렬 및 보간
- 보간으로 추정한 자막의 색상 구분
- 이전·현재·다음 대사를 동시에 표시
- 발화 경계를 고려한 약 15분 단위 분할
- GPU 및 전용 학습 앱 없이 사용 가능

이 문서는 관련 소프트웨어의 개략적인 조사이며, 직접 설치하여 비교 시험한 결과나 성능 벤치마크가 아니다. Speech Trinity의 기술적 우월성이나 기능 조합의 유일성을 주장하지 않는다.

[README로 돌아가기](README.md)
