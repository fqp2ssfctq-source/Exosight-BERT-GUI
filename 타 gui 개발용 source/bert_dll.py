"""
bert_dll.py — Exosight T0103 BERT DLL Wrapper
==============================================
BertDll 클래스와 관련 상수/파싱 함수 모음.
EXO 8ch BERT GUI 및 자동 측정 GUI에서 공용으로 import하여 사용.

사용 예:
    from bert_dll import BertDll, parse_all_ber, CH_NUM

    bert = BertDll("T01xxHidDevApiDllWindows64.dll")
    bert.init_dll()
    ids = bert.scan_devices()
    bert.set_prod_id(ids[0])

    # PPG 설정
    bert.set_dev_params(bert_mode=1, fec_mode=2, fec_type=0,
                        fec_align=0, data_rate=53125000000,
                        prbs=PRBS_VAL["PRBS31/31Q"])

    # BER 읽기
    ber = bert.get_all_ber()   # list[dict], 채널당 1개
    print(ber[0]["pre_ber"], ber[0]["post_ber"])

채널 인덱스:
    모든 메서드의 ch 파라미터는 0-based (0~7).
    내부적으로 buf[7] = ch + 1 로 변환 (장치는 1-indexed).
"""
import ctypes
from ctypes import CDLL, c_uint8, byref
import struct
import os

CH_NUM = 8

# ─── DLL 기본 경로 ──────────────────────────────────────────────────────────────
DLL_NAME = "T01xxHidDevApiDllWindows64.dll"
DLL_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), DLL_NAME)

# ─── Go Command IDs ─────────────────────────────────────────────────────────────
GOCMD_GET_ALLCH_MAIN_BER   = 2        # 전 채널 BER 읽기 (출력 1280바이트)
GOCMD_SET_CH_AUTO_PEAK_CFG = 0x155E   # CTLE Peak 설정 (buf[pb+7]=1:수동, 0:auto)
GOCMD_SET_CH_TX_TAPFIR     = 0x155F   # TX FIR 탭 설정
GOCMD_SET_CH_AUTO_GAIN_CFG = 0x1562   # RX Gain 설정 (buf[pb+7]=1:수동, 0:auto)
GOCMD_SET_CH_RX_ED         = 0x1564   # ED Enable 설정 (buf[pb]=0/1)
GOCMD_SET_DEV_PARAM_ALL    = 0x1566   # PPG 전체 설정 (입력 292바이트)
GOCMD_GET_DEV_PARAM_ALL    = 0x1567   # PPG 전체 읽기 (출력 256바이트)
GOCMD_GET_CH_PARAM_ALL     = 0x1569   # 채널 파라미터 읽기 (출력 256바이트)

# ─── PRBS 패턴 ──────────────────────────────────────────────────────────────────
PRBS_OPTIONS = [
    ("PRBS7",        0x100), ("PRBS9",        0x101),
    ("PRBS10",       0x102), ("PRBS11/11Q",   0x103),
    ("PRBS13/13Q",   0x104), ("PRBS15/15Q",   0x105),
    ("PRBS23/23Q",   0x106), ("PRBS31/31Q",   0x107),
    ("PRBS20",       0x108), ("PRBS49",       0x109),
    ("PRBS58",       0x10A), ("JP03A",        0x200),
    ("JP03B",        0x201), ("Square",       0x202),
    ("SSPRQ",        0x203), ("Linearity",    0x204),
]
PRBS_LABELS = [p[0] for p in PRBS_OPTIONS]
PRBS_VAL    = {p[0]: p[1] for p in PRBS_OPTIONS}
PRBS_NAME   = {p[1]: p[0] for p in PRBS_OPTIONS}

# ─── FEC Type ───────────────────────────────────────────────────────────────────
FEC_TYPE_OPTIONS = ["Single", "Combined(4CH)", "Combined(8CH)"]
FEC_TYPE_VAL     = {"Single": 0, "Combined(4CH)": 1, "Combined(8CH)": 2}
FEC_TYPE_NAME    = {0: "Single", 1: "Combined(4CH)", 2: "Combined(8CH)"}

# ─── FEC Align ──────────────────────────────────────────────────────────────────
FEC_ALIGN_OPTIONS = [
    "M00 (1CH-1CH-1CH)",    "M21 (2CH-1CH-2CH) 5s",
    "M22 (2CH-1CH-2CH) 10s","M23 (2CH-1CH-2CH) 15s",
    "M24 (2CH-1CH-2CH) 20s",
]
FEC_ALIGN_VAL  = {v: i for i, v in enumerate(FEC_ALIGN_OPTIONS)}
FEC_ALIGN_NAME = {i: v for i, v in enumerate(FEC_ALIGN_OPTIONS)}

# ─── Data Rate Presets ──────────────────────────────────────────────────────────
DATARATE_PRESETS = [
    ("1.25 Gbps",     1250000000),  ("2.5 Gbps",      2500000000),
    ("9.953 Gbps",    9953280000),  ("10.3125 Gbps",  10312500000),
    ("25.78125 Gbps", 25781250000), ("26.5625 GBd",   26562500000),
    ("27.9528 Gbps",  27952800000), ("28.09375 GBd",  28093750000),
    ("53.125 Gbps",   53125000000), ("Custom",        None),
]
DR_LABELS = [d[0] for d in DATARATE_PRESETS]
DR_VAL    = {d[0]: d[1] for d in DATARATE_PRESETS}


# ─── BertDll ────────────────────────────────────────────────────────────────────
class BertDll:
    """
    T01xxHidDevApiDllWindows64.dll ctypes 래퍼.

    연결 순서:
        dll = BertDll(dll_path)
        dll.init_dll()
        ids = dll.scan_devices()   # 연결된 장치 Product ID 목록
        dll.set_prod_id(ids[0])    # 제어할 장치 선택
    """

    def __init__(self, dll_path=DLL_DEFAULT):
        self.dll = CDLL(dll_path)
        self._prod_id_buf = None

    # ── 장치 열거 / 연결 ────────────────────────────────────────────────────────
    def init_dll(self):
        """DLL 초기화. 사용 전 반드시 호출."""
        return bool(self.dll.DevApi_DevlistInitDevDll(0, 0, 1, 0))

    def scan_devices(self):
        """연결된 장치의 Product ID 문자열 목록 반환."""
        buf   = (c_uint8 * (128 * 34 + 1))()
        count = self.dll.DevApi_T0103DevlistGetDevProductIdStrList(byref(buf))
        if count <= 0:
            return []
        raw = bytes(buf).decode("ascii", errors="replace").rstrip("\x00")
        ids = [s.strip() for s in raw.split(";") if s.strip() and len(s.strip()) >= 32]
        return ids[:count]

    def is_connected(self, prod_id_str):
        """지정한 Product ID 장치가 현재 연결 상태인지 확인."""
        return bool(self.dll.DevApi_T0103DevlistGetDevConnecttedStatus(
            0, self._make_prod_id_buf(prod_id_str)))

    def set_prod_id(self, prod_id_str):
        """제어할 장치를 Product ID로 선택."""
        self._prod_id_buf = self._make_prod_id_buf(prod_id_str)

    def _make_prod_id_buf(self, prod_id_str):
        raw = prod_id_str.encode("ascii")[:32].ljust(32, b'\x00')
        return (c_uint8 * 33)(*raw, 0)

    @property
    def pid(self):
        return self._prod_id_buf

    # ── Go Command 저수준 ───────────────────────────────────────────────────────
    def go_cmd(self, cmd, in_bytes, out_len, wait_ms=200):
        """
        Go Command 실행.
        in_bytes : 입력 버퍼 (bytes). 커맨드 버퍼 36바이트 + 파라미터 버퍼.
        out_len  : 출력 버퍼 크기. 0이면 응답 없음.
        반환값   : 출력 bytes 또는 성공 시 b"", 실패 시 None.
        """
        try:
            in_len  = len(in_bytes)
            in_arr  = (c_uint8 * in_len)(*in_bytes) if in_len > 0 else None
            out_arr = (c_uint8 * out_len)() if out_len > 0 else None
            rc = self.dll.DevApi_T0103Cmd(
                0, self.pid, cmd, 0, 0, 0, 0, wait_ms,
                in_len,  byref(in_arr)  if in_arr  else None,
                out_len, byref(out_arr) if out_arr else None)
            if not rc:
                return None
            return bytes(out_arr) if out_arr else b""
        except Exception:
            return None

    # ── Single Commands (Direct DLL call) ──────────────────────────────────────
    def clear_ber(self, ch):
        """채널 BER 카운터 초기화. ch: 0-based."""
        return bool(self.dll.DevApi_PbertClearChBer(0, self.pid, ch, 0))

    def set_rx_pol(self, ch, pol):
        """RX 극성 설정. pol: True/False. ch: 0-based."""
        return bool(self.dll.DevApi_PbertSetRxPol(0, self.pid, ch, 0, int(pol)))

    def set_tx_mute(self, ch, mute):
        """TX Mute 설정. mute: True/False. ch: 0-based."""
        return bool(self.dll.DevApi_PbertSetTxMute(0, self.pid, ch, 0, int(mute)))

    def set_tx_inject_error(self, ch, errors):
        """TX Error Inject. errors: 주입할 에러 수. ch: 0-based."""
        return bool(self.dll.DevApi_PbertSetTxInjectError(0, self.pid, ch, 0, errors, 1))

    def set_trigger_freq_div(self, ch, div):
        """Trigger 주파수 분주비 설정. ch: 0-based."""
        return bool(self.dll.DevApi_PbertSetTriggerFreqDiv(0, self.pid, ch, div))

    def set_trigger_amplitude(self, ch, amp):
        """Trigger 진폭 설정 (mV). ch: 0-based."""
        return bool(self.dll.DevApi_PbertSetTriggerAmplitude(0, self.pid, ch, amp))

    def get_trigger_params(self):
        """Trigger 파라미터 읽기. 반환: {"freq_div": int} 또는 None."""
        buf = (c_uint8 * 256)()
        rc  = self.dll.DevApi_PbertGetTriggerChParam(0, self.pid, 0, byref(buf))
        if not rc:
            return None
        freq_div = int.from_bytes(bytes(buf)[0:2], "big")
        return {"freq_div": freq_div}

    # ── Go Commands ─────────────────────────────────────────────────────────────
    def get_dev_params(self):
        """PPG 전체 설정 읽기. 반환: dict 또는 None. → parse_dev_params 참조."""
        buf = bytearray(36)
        raw = self.go_cmd(GOCMD_GET_DEV_PARAM_ALL, bytes(buf), 256, 200)
        return parse_dev_params(raw) if raw is not None else None

    def set_dev_params(self, bert_mode, fec_mode, fec_type, fec_align, data_rate, prbs):
        """
        PPG 전체 설정 쓰기.
        bert_mode : 0=NRZ, 1=PAM4
        fec_mode  : 0=None, 2=KP4
        fec_type  : FEC_TYPE_VAL 참조
        fec_align : FEC_ALIGN_VAL 참조
        data_rate : bps (int), 예) 53125000000
        prbs      : PRBS_VAL 참조, 예) PRBS_VAL["PRBS31/31Q"]
        소요시간  : ~8~10초 (buf[8]=2 → PPG 재시작)
        """
        buf = bytearray(292)
        buf[8] = 2
        pb = 36
        buf[pb+8]  = bert_mode
        buf[pb+9]  = fec_mode
        struct.pack_into(">Q", buf, pb+10, data_rate)
        struct.pack_into(">H", buf, pb+18, prbs)
        buf[pb+20] = fec_type
        buf[pb+21] = fec_align
        return self.go_cmd(GOCMD_SET_DEV_PARAM_ALL, bytes(buf), 0, 500) is not None

    def get_ch_params(self, ch):
        """채널 파라미터 읽기. 반환: dict 또는 None. → parse_ch_params 참조. ch: 0-based."""
        buf = bytearray(36)
        buf[7] = ch + 1
        raw = self.go_cmd(GOCMD_GET_CH_PARAM_ALL, bytes(buf), 256, 200)
        return parse_ch_params(raw) if raw is not None else None

    def set_tapfir(self, ch, pre2, pre1, main, post1, post2, post3):
        """TX FIR 탭 설정. 각 값: -32767~32767. ch: 0-based."""
        buf = bytearray(88)
        buf[7] = ch + 1
        pb = 36
        symbol = 0
        for (val, bit), ofs in zip(
                [(pre2,0),(pre1,1),(main,2),(post1,3),(post2,4),(post3,5)],
                [3, 5, 7, 9, 11, 13]):
            if val < 0:
                symbol |= (1 << bit)
                val = -val
            struct.pack_into(">H", buf, pb+ofs, val)
        struct.pack_into(">H", buf, pb+1, symbol)
        return self.go_cmd(GOCMD_SET_CH_TX_TAPFIR, bytes(buf), 0, 100) is not None

    def set_ctle(self, ch, peak):
        """CTLE Peak 수동 설정. peak: 0~31. ch: 0-based."""
        buf = bytearray(88)
        buf[7] = ch + 1
        pb = 36
        buf[pb+7] = 1
        struct.pack_into(">I", buf, pb+8, peak)
        return self.go_cmd(GOCMD_SET_CH_AUTO_PEAK_CFG, bytes(buf), 0, 100) is not None

    def set_ctle_auto(self, ch):
        """CTLE 하드웨어 Auto 모드 활성화. ch: 0-based."""
        buf = bytearray(88)
        buf[7] = ch + 1
        pb = 36
        buf[pb+7] = 0
        return self.go_cmd(GOCMD_SET_CH_AUTO_PEAK_CFG, bytes(buf), 0, 100) is not None

    def set_rx_gain(self, ch, gain):
        """RX Gain 수동 설정. gain: 0~31. ch: 0-based."""
        buf = bytearray(88)
        buf[7] = ch + 1
        pb = 36
        buf[pb+7] = 1
        struct.pack_into(">I", buf, pb+8, gain)
        return self.go_cmd(GOCMD_SET_CH_AUTO_GAIN_CFG, bytes(buf), 0, 100) is not None

    def set_rx_gain_auto(self, ch):
        """RX Gain 하드웨어 Auto 모드 활성화. ch: 0-based."""
        buf = bytearray(88)
        buf[7] = ch + 1
        pb = 36
        buf[pb+7] = 0
        return self.go_cmd(GOCMD_SET_CH_AUTO_GAIN_CFG, bytes(buf), 0, 100) is not None

    def set_rx_ed(self, ch, enable):
        """ED(Error Detector) Enable/Disable. ch: 0-based."""
        buf = bytearray(88)
        buf[7] = ch + 1
        pb = 36
        buf[pb] = int(enable)
        return self.go_cmd(GOCMD_SET_CH_RX_ED, bytes(buf), 0, 100) is not None

    def get_all_ber(self):
        """
        전 채널 BER 읽기.
        반환: list[dict] (채널 0~7), 각 dict 키 → parse_all_ber 참조.
        소요시간: 최대 3초.
        """
        buf = bytearray(36)
        raw = self.go_cmd(GOCMD_GET_ALLCH_MAIN_BER, bytes(buf), 1280, 3000)
        return parse_all_ber(raw) if raw is not None else None

    def clear_all_ber(self):
        """전 채널 BER 카운터 초기화."""
        return all(self.clear_ber(ch) for ch in range(CH_NUM))


# ─── Parse Functions ────────────────────────────────────────────────────────────
def parse_dev_params(raw):
    """
    get_dev_params() 원시 버퍼 → dict.
    키: bert_mode(0=NRZ/1=PAM4), fec_mode(0=None/2=KP4),
        data_rate(bps), prbs(코드), fec_type, fec_align
    """
    return {
        "bert_mode": raw[8],
        "fec_mode":  raw[9],
        "data_rate": int.from_bytes(raw[10:18], "big"),
        "prbs":      int.from_bytes(raw[18:20], "big"),
        "fec_type":  raw[20],
        "fec_align": raw[21],
    }


def parse_ch_params(raw):
    """
    get_ch_params() 원시 버퍼 → dict.
    키: rx_pol(0/1), tx_mute(0/1),
        fir: {"pre2","pre1","main","post1","post2","post3"} 각 int
    """
    sym  = int.from_bytes(raw[18:20], "big")
    vals = [int.from_bytes(raw[20+i*2:22+i*2], "big") for i in range(6)]
    fir  = {}
    for i, name in enumerate(["pre2","pre1","main","post1","post2","post3"]):
        v = vals[i]
        if sym & (1 << i):
            v = -v
        fir[name] = v
    return {"rx_pol": raw[4], "tx_mute": raw[5], "fir": fir}


def _parse_ber_float(raw, b, sym_off, base_off, exp_off):
    sym  = raw[b + sym_off]
    base = int.from_bytes(raw[b+base_off : b+base_off+4], "big")
    exp  = int.from_bytes(raw[b+exp_off  : b+exp_off+2],  "big")
    if sym & 0x01: base = -base
    if sym & 0x02: exp  = -exp
    if base == 0:
        return 0.0
    try:
        return (base / 1e6) * (10 ** exp)
    except (OverflowError, ValueError):
        return 0.0


def parse_all_ber(raw):
    """
    get_all_ber() 원시 버퍼 (1280바이트, 160바이트/채널) → list[dict].

    각 dict 키:
        prbs_lock  : bool  — PRBS 패턴 동기화 여부
        fec_lock   : bool  — KP4 FEC 정렬 상태 (fec_mode==2 시만 유효)
        fec_mode   : int   — 0=None, 2=KP4
        pre_ber    : float — FEC 입력 BER (KP4: pre_err/bits, No-FEC: 측정값)
        post_ber   : float — FEC 출력 BER (KP4: post_err/bits, No-FEC: 0.0)
        pre_err    : int   — FEC 입력 에러 수
        post_err   : int   — FEC 미정정 에러 수
        corrected  : int   — FEC 정정 심볼 수 (KP4만 유효)
        bits       : int   — 총 비트 수
        errors     : int   — 표시 에러 수 (KP4=post_err, No-FEC=err_cnt)
        test_s     : float — 측정 시간 (초)
        lock_s     : float — Lock 유지 시간 (초)
        snr        : float — SNR (dB)
        ctle       : int   — 실제 CTLE 값 (장치 읽기)
        gain       : int   — 실제 Gain 값 (장치 읽기)
        ed_en      : int   — ED Enable 상태
    """
    result = []
    for ch in range(CH_NUM):
        b = ch * 160
        b0  = raw[b]
        b3  = raw[b+3]
        mode      = b0 & 0x0F
        fec_mode  = (b0 >> 4) & 0x0F
        fec_lock  = (b3 >> 3) & 1
        prbs_lock = (b3 >> 4) & 1
        test_ms   = int.from_bytes(raw[b+4:b+8],  "big")
        lock_ms   = int.from_bytes(raw[b+8:b+12], "big")

        if fec_mode == 2:  # KP4 FEC
            corrected = int.from_bytes(raw[b+12:b+20], "big")
            post_err  = int.from_bytes(raw[b+20:b+28], "big")
            pre_err   = int.from_bytes(raw[b+28:b+36], "big")
            all_bits  = int.from_bytes(raw[b+36:b+44], "big")
            pre_ber   = pre_err  / all_bits if all_bits > 0 else 0.0
            post_ber  = post_err / all_bits if all_bits > 0 else 0.0
            bit_cnt   = all_bits
            err_cnt   = post_err
        else:              # NRZ / PAM4 No-FEC
            err_cnt   = int.from_bytes(raw[b+28:b+36], "big")
            bit_cnt   = int.from_bytes(raw[b+36:b+44], "big")
            all_ber_v = _parse_ber_float(raw, b, 44, 45, 49)
            corrected = 0
            post_err  = 0
            pre_err   = err_cnt
            post_ber  = 0.0
            pre_ber   = all_ber_v

        snr   = int.from_bytes(raw[b+65:b+67], "big") / 100.0
        ctle  = raw[b+67] & 0x7F
        gain  = raw[b+68] & 0x7F
        ed_en = raw[b+71]

        result.append({
            "mode": mode, "fec_mode": fec_mode,
            "fec_lock": bool(fec_lock), "prbs_lock": bool(prbs_lock),
            "test_s":  test_ms / 1000.0, "lock_s": lock_ms / 1000.0,
            "bits":    bit_cnt,  "errors":   err_cnt,
            "corrected": corrected,
            "pre_err": pre_err,  "post_err": post_err,
            "pre_ber": pre_ber,  "post_ber": post_ber,
            "snr": snr, "ctle": ctle, "gain": gain, "ed_en": ed_en,
        })
    return result
