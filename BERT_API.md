# Exosight T0103 BERT API Reference

`bert_dll.py` — BertDll 클래스 및 관련 상수/파싱 함수 모음.  
EXO 8ch BERT GUI(`EXO 8ch BERT_v1_0_0.pyw`)와 자동 측정 GUI에서 공용으로 import.

```python
from bert_dll import BertDll, parse_all_ber, CH_NUM, PRBS_VAL, FEC_TYPE_VAL, FEC_ALIGN_VAL
```

---

## 파일 구성

| 파일 | 역할 |
|------|------|
| `bert_dll.py` | DLL 래퍼 + 상수 + 파싱 함수 (공용 모듈) |
| `EXO 8ch BERT_v1_0_0.pyw` | 8채널 BERT 제어 GUI (bert_dll.py import) |
| `T01xxHidDevApiDllWindows64.dll` | Exosight T0103 HID 장치 드라이버 DLL |
| `bert_last_config.json` | GUI 마지막 설정 자동 저장 파일 |

---

## 연결 순서

```python
from bert_dll import BertDll, PRBS_VAL, FEC_TYPE_VAL, FEC_ALIGN_VAL

bert = BertDll("T01xxHidDevApiDllWindows64.dll")
bert.init_dll()

ids = bert.scan_devices()   # ["00000003010001010c00012e00000567", ...]
bert.set_prod_id(ids[0])    # 제어할 장치 선택

# 연결 확인
ok = bert.is_connected(ids[0])
```

---

## BertDll 메서드

### 장치 열거

| 메서드 | 설명 | 반환 |
|--------|------|------|
| `init_dll()` | DLL 초기화. 사용 전 반드시 호출 | bool |
| `scan_devices()` | 연결된 장치 Product ID 목록 | list[str] |
| `is_connected(prod_id)` | 장치 연결 상태 확인 | bool |
| `set_prod_id(prod_id)` | 제어할 장치 선택 | — |

### PPG 설정

| 메서드 | 설명 | 소요시간 |
|--------|------|---------|
| `get_dev_params()` | PPG 전체 설정 읽기 → `parse_dev_params` dict | ~200ms |
| `set_dev_params(bert_mode, fec_mode, fec_type, fec_align, data_rate, prbs)` | PPG 전체 설정 쓰기 + PPG 재시작 | **~8~10초** |

```python
bert.set_dev_params(
    bert_mode  = 1,                        # 0=NRZ, 1=PAM4
    fec_mode   = 2,                        # 0=None, 2=KP4
    fec_type   = FEC_TYPE_VAL["Single"],   # 0
    fec_align  = FEC_ALIGN_VAL["M00 (1CH-1CH-1CH)"],  # 0
    data_rate  = 53125000000,              # bps
    prbs       = PRBS_VAL["PRBS31/31Q"],   # 0x107
)
```

### TX 채널 설정 (ch: 0-based, 0~7)

| 메서드 | 설명 |
|--------|------|
| `set_tapfir(ch, pre2, pre1, main, post1, post2, post3)` | FIR 탭 설정. 각 값 -32767~32767 |
| `set_tx_mute(ch, mute)` | TX Mute. mute=True/False |
| `set_tx_inject_error(ch, errors)` | Error Inject. errors=주입 수 |

```python
bert.set_tapfir(0, pre2=0, pre1=0, main=76, post1=0, post2=0, post3=0)
bert.set_tx_mute(0, False)
```

### RX 채널 설정 (ch: 0-based, 0~7)

| 메서드 | 설명 |
|--------|------|
| `set_rx_pol(ch, pol)` | RX 극성. pol=True/False |
| `set_ctle(ch, peak)` | CTLE 수동 설정. peak=0~31 |
| `set_ctle_auto(ch)` | CTLE 하드웨어 Auto 모드 활성화 |
| `set_rx_gain(ch, gain)` | RX Gain 수동 설정. gain=0~31 |
| `set_rx_gain_auto(ch)` | RX Gain 하드웨어 Auto 모드 활성화 |
| `set_rx_ed(ch, enable)` | ED Enable. enable=True/False |
| `get_ch_params(ch)` | 채널 파라미터 읽기 → `parse_ch_params` dict |

### BER 제어

| 메서드 | 설명 | 소요시간 |
|--------|------|---------|
| `clear_ber(ch)` | 채널 BER 카운터 초기화 | 즉시 |
| `clear_all_ber()` | 전 채널 BER 초기화 | 즉시 |
| `get_all_ber()` | 전 채널 BER 읽기 → list[dict] | **최대 3초** |

### Trigger

| 메서드 | 설명 |
|--------|------|
| `set_trigger_freq_div(ch, div)` | 주파수 분주비. div: 2/4/8/12/24/40/120 |
| `set_trigger_amplitude(ch, amp)` | 진폭(mV) |
| `get_trigger_params()` | {"freq_div": int} 또는 None |

---

## 반환 딕셔너리 구조

### `get_dev_params()` → `parse_dev_params(raw)`

```python
{
    "bert_mode": 1,           # 0=NRZ, 1=PAM4
    "fec_mode":  2,           # 0=None, 2=KP4
    "data_rate": 53125000000, # bps
    "prbs":      0x107,       # PRBS 코드
    "fec_type":  0,           # FEC_TYPE_VAL 참조
    "fec_align": 0,           # FEC_ALIGN_VAL 참조
}
```

### `get_ch_params(ch)` → `parse_ch_params(raw)`

```python
{
    "rx_pol":  0,             # RX 극성 (0/1)
    "tx_mute": 0,             # TX Mute (0/1)
    "fir": {
        "pre2": 0, "pre1": 0, "main": 76,
        "post1": 0, "post2": 0, "post3": 0
    }
}
```

### `get_all_ber()` → `parse_all_ber(raw)` — list[dict] (채널 0~7)

```python
{
    "prbs_lock": True,        # PRBS 패턴 동기화 여부
    "fec_lock":  True,        # KP4 FEC 정렬 상태 (fec_mode==2 시만 유효)
    "fec_mode":  2,           # 0=None, 2=KP4
    "pre_ber":   9.3e-12,     # FEC 입력 BER
    "post_ber":  0.0,         # FEC 출력 BER (No-FEC: 0.0)
    "pre_err":   1,           # FEC 입력 에러 수
    "post_err":  0,           # FEC 미정정 에러 수
    "corrected": 1,           # FEC 정정 심볼 수 (KP4만 유효)
    "bits":      1076000000000,
    "errors":    0,           # 표시 에러 (KP4=post_err, No-FEC=err_cnt)
    "test_s":    10.0,        # 측정 시간(초)
    "lock_s":    10.0,        # Lock 유지 시간(초)
    "snr":       22.94,       # SNR(dB)
    "ctle":      0,           # 실제 CTLE 값 (장치 읽기)
    "gain":      1,           # 실제 Gain 값 (장치 읽기)
    "ed_en":     1,           # ED Enable 상태
}
```

---

## 상수

### PRBS 패턴

```python
PRBS_VAL["PRBS31/31Q"]   # → 0x107
PRBS_VAL["PRBS7"]        # → 0x100
PRBS_VAL["SSPRQ"]        # → 0x203
PRBS_NAME[0x107]         # → "PRBS31/31Q"
```

### FEC Type

```python
FEC_TYPE_VAL["Single"]         # → 0
FEC_TYPE_VAL["Combined(4CH)"]  # → 1
FEC_TYPE_VAL["Combined(8CH)"]  # → 2
```

### FEC Align

```python
FEC_ALIGN_VAL["M00 (1CH-1CH-1CH)"]     # → 0
FEC_ALIGN_VAL["M21 (2CH-1CH-2CH) 5s"]  # → 1
```

### Data Rate

```python
DR_VAL["53.125 Gbps"]    # → 53125000000
DR_VAL["25.78125 Gbps"]  # → 25781250000
```

---

## 자동 측정 GUI 개발 시 사용 예

```python
import time
from bert_dll import BertDll, PRBS_VAL, FEC_TYPE_VAL, FEC_ALIGN_VAL

bert = BertDll()        # DLL_DEFAULT (같은 폴더의 .dll 자동 탐색)
bert.init_dll()
ids = bert.scan_devices()
bert.set_prod_id(ids[0])

# PPG 설정
bert.set_dev_params(1, 2, 0, 0, 53125000000, PRBS_VAL["PRBS31/31Q"])
time.sleep(10)          # PPG 재시작 대기

# 전 채널 TX 설정
for ch in range(8):
    bert.set_tapfir(ch, 0, 0, 76, 0, 0, 0)
    bert.set_tx_mute(ch, False)
    bert.set_rx_ed(ch, True)

# 측정
bert.clear_all_ber()
time.sleep(10)          # 누적 시간
ber = bert.get_all_ber()

for ch, b in enumerate(ber):
    print(f"CH{ch}: Lock={b['prbs_lock']}, Pre BER={b['pre_ber']:.3E}, "
          f"Post BER={b['post_ber']:.3E}, Time={b['test_s']:.1f}s")
```

---

## 주의사항

- **채널 인덱스**: 모든 메서드 `ch` 파라미터는 **0-based** (0~7).  
  내부적으로 `buf[7] = ch + 1` 로 변환 (장치는 1-indexed).
- **`set_dev_params` 소요시간**: PPG 재시작으로 약 8~10초 블로킹.  
  GUI에서는 반드시 별도 스레드 또는 busy 표시 필요.
- **`get_all_ber` 소요시간**: 최대 3초 (wait_ms=3000).
- **Go Command 버퍼**: 커맨드 버퍼 36바이트 + 파라미터 버퍼(있을 경우).  
  매뉴얼의 "Input Buffer Size 0" 표기도 실제로는 36바이트 필요.
- **DLL 위치**: `T01xxHidDevApiDllWindows64.dll`은 스크립트와 같은 폴더에 위치해야 함.
