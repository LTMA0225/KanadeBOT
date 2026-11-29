# -*- coding: utf-8 -*-
r"""
Kanade (小奏) Low-VRAM Fast Resident HTTP TTS Server (D:\AstrBot_TTS\tts_server.py)

Optimizations for RTX 3050 4 GB VRAM:
  1. Disables `torch_static_cuda_graph` (CUDAGraph=0) -> fixes >60s freeze & duplicate weights
  2. Caches reference audio (`ref_kzj/ref.wav`) once on startup, then offloads
     `cnhuhbert_model` (~189 MB), `sv_model`, and `bert_model` (~651 MB) to CPU!
     -> Resident GPU VRAM drops from ~1.8-4.0 GB down to ~400-550 MB!
  3. Safe device-aware BERT hook: Japanese (`ja`) runs 100% on GPU (~1.5-2.4s/utterance),
     and occasional Chinese (`zh`) safely runs RoBERTa on CPU without crashing!
  4. Exposes OpenAI-compatible `POST /v1/audio/speech` for AstrBot (`openai_tts_api`)
     plus `POST /tts` (for fast-path `say_kzj.py`) and `GET /health`.
  5. Smart Japanese extractor: when AstrBot passes bilingual `日文原文\n中文：中文翻译`,
     synthesizes ONLY the Japanese portion so小奏 never reads the Chinese translation aloud!
"""

import os
import io
import re
import sys
import time
import json
import asyncio
import argparse

# MUST set before importing GPT-SoVITS / tools.acceleration!
os.environ["CUDAGraph"] = "0"
os.environ.setdefault("NLTK_DATA", r"D:\AstrBot_TTS\nltk_data")

ROOT = r"D:\AstrBot_TTS\GPT-SoVITS-main"
BASE_DIR = r"D:\AstrBot_TTS"
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if os.path.join(ROOT, "GPT_SoVITS") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "GPT_SoVITS"))

import numpy as np
import soundfile as sf
import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel

from GPT_SoVITS.TTS_infer_pack.TTS import TTS, TTS_Config

# Regex helpers for clean Japanese extraction from bilingual text
_KANA_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF]")
_CJK_RE = re.compile(r"[\u4E00-\u9FFF]")
_URL_RE = re.compile(r"https?://\S+")
_ZH_LABEL_RE = re.compile(
    r"^\s*(?:【?\s*(?:中文|中译|翻译|译文|汉语|中文翻译)\s*】?\s*[:：]|[\(（]\s*(?:中文|翻译|译)?\s*[:：]?)"
)
_JP_LABEL_RE = re.compile(r"^\s*【?\s*(?:日文|日语|原文|日文原文|JP)\s*】?\s*[:：]\s*", re.IGNORECASE)


def extract_speech_text(raw_text: str, requested_lang: str = "ja") -> tuple[str, str]:
    """
    Extract clean speakable text and target language.
    When bilingual output like:
        おはよう…今日もちゃんと休めた？
        中文：早安…今天也有好好休息吗？
    or:
        おはよう…今日もちゃんと休めた？
        （早安…今天也有好好休息吗？）
    is received, returns ONLY the Japanese part (`おはよう…今日もちゃんと休めた？`, 'ja').
    """
    text = (raw_text or "").strip()
    if not text:
        return "", requested_lang

    # Remove URLs and markdown emphasis/code ticks
    text = _URL_RE.sub("", text)
    text = re.sub(r"[`*_#~>]+", "", text)

    if requested_lang == "zh":
        cleaned = re.sub(r"\s+", " ", text).strip()
        return cleaned, "zh"

    # Split into non-empty lines to separate Japanese original from Chinese translation
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    jp_lines = []
    for idx, ln in enumerate(lines):
        # Stop or skip explicit Chinese translation lines
        if _ZH_LABEL_RE.match(ln):
            # If the line starts with '(' / '（' and has kana, it might be a Japanese parenthetical; otherwise it's ZH translation!
            if ln[0] in "(（" and _KANA_RE.search(ln) and not re.match(r"^\s*[\(（]\s*(?:中文|翻译|译)", ln):
                pass
            else:
                continue
        # Strip explicit Japanese label prefixes like "日文：" / "原文："
        ln_clean = _JP_LABEL_RE.sub("", ln).strip()
        if not ln_clean:
            continue
        # Strip inline trailing parenthetical Chinese translation on the same line:
        # e.g. "おはよう！（早安！）" -> keep "おはよう！" if the part inside (...) has CJK and NO kana
        def _strip_zh_paren(m):
            inner = m.group(1)
            if _CJK_RE.search(inner) and not _KANA_RE.search(inner):
                return ""
            return m.group(0)

        ln_clean = re.sub(r"[（(]([^）)]{2,})[）)]", _strip_zh_paren, ln_clean).strip()
        if not ln_clean:
            continue

        # If we already collected Japanese lines (with kana) and this subsequent line has NO kana (pure Chinese translation), skip it!
        if jp_lines and _KANA_RE.search("".join(jp_lines)) and not _KANA_RE.search(ln_clean):
            continue
        jp_lines.append(ln_clean)

    final_text = "。".join(
        ln.rstrip("。.") if i < len(jp_lines) - 1 and ln[-1] not in "。！？…!?" else ln
        for i, ln in enumerate(jp_lines)
    ).strip()
    if not final_text:
        final_text = re.sub(r"\s+", " ", text).strip()

    # Auto-detect language: default to 'ja' whenever kana exists or voice='ja'; fall back to 'zh' only if explicitly requested
    lang = "ja" if requested_lang != "zh" else "zh"
    return final_text, lang


def patch_safe_cpu_bert(tts: TTS):
    """Move Chinese RoBERTa to CPU (saving ~651 MB VRAM!) while keeping zh fallback 100% crash-free."""
    if getattr(tts, "bert_model", None) is None:
        return
    tts.bert_model = tts.bert_model.float().to("cpu")
    tp = tts.text_preprocessor
    tp.bert_model = tts.bert_model

    def _safe_get_bert_feature(text: str, word2ph: list) -> torch.Tensor:
        bert_dev = next(tp.bert_model.parameters()).device
        with torch.no_grad():
            inputs = tp.tokenizer(text, return_tensors="pt")
            for k in inputs:
                inputs[k] = inputs[k].to(bert_dev)
            res = tp.bert_model(**inputs, output_hidden_states=True)
            res = torch.cat(res["hidden_states"][-3:-2], -1)[0].cpu()[1:-1]
        assert len(word2ph) == len(text)
        phone_level_feature = [res[i].repeat(word2ph[i], 1) for i in range(len(word2ph))]
        return torch.cat(phone_level_feature, dim=0).T

    tp.get_bert_feature = _safe_get_bert_feature


class KanadeEngine:
    def __init__(self, cfg_path: str = os.path.join(BASE_DIR, "kzj_voice.json")):
        self.cfg_path = cfg_path
        self.cfg = json.load(open(cfg_path, encoding="utf-8"))
        self.prompt_text = open(self.cfg["prompt_text_file"], encoding="utf-8").read().strip()
        self.prompt_lang = self.cfg.get("prompt_lang", "ja")
        self.default_lang = self.cfg.get("text_lang", "ja")
        self.default_speed = float(self.cfg.get("speed", 1.0))
        self.ref_path = self.cfg["ref"]
        self.lock = asyncio.Lock()
        self.ready = False
        self.load_sec = 0.0
        self.tts: TTS | None = None

    def load(self):
        t0 = time.time()
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        conf = TTS_Config({
            "custom": {
                "device": dev,
                "is_half": dev == "cuda",
                "version": "v2Pro",
                "t2s_weights_path": self.cfg["s1"],
                "vits_weights_path": self.cfg["s2"],
                "cnhuhbert_base_path": "GPT_SoVITS/pretrained_models/chinese-hubert-base",
                "bert_base_path": "GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large",
            }
        })
        self.tts = TTS(conf)
        self.tts.set_ref_audio(self.ref_path)

        # Offload startup-only / zh-only heavy encoders off the 4 GB GPU!
        if dev == "cuda":
            if getattr(self.tts, "cnhuhbert_model", None) is not None:
                self.tts.cnhuhbert_model = self.tts.cnhuhbert_model.to("cpu")
            if getattr(self.tts, "sv_model", None) is not None and hasattr(self.tts.sv_model, "to"):
                try:
                    self.tts.sv_model = self.tts.sv_model.to("cpu")
                except Exception:
                    pass
            patch_safe_cpu_bert(self.tts)
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()

        # Quick warmup so first chat message has zero CUDA kernel JIT delay
        try:
            self._synth_sync("おはよう。", "ja", self.default_speed, seed=42)
            if dev == "cuda":
                torch.cuda.empty_cache()
        except Exception as e:
            print(f"[KanadeTTS] Warmup warning: {e}", flush=True)

        self.load_sec = round(time.time() - t0, 2)
        self.ready = True
        vram = self.vram_stats()
        print(
            f"[KanadeTTS] READY in {self.load_sec}s | device={dev} | "
            f"VRAM alloc={vram['alloc_mb']}MB peak={vram['peak_mb']}MB | ref={self.ref_path}",
            flush=True,
        )

    def vram_stats(self) -> dict:
        if not torch.cuda.is_available():
            return {"alloc_mb": 0, "reserved_mb": 0, "peak_mb": 0}
        return {
            "alloc_mb": round(torch.cuda.memory_allocated() / 1e6, 1),
            "reserved_mb": round(torch.cuda.memory_reserved() / 1e6, 1),
            "peak_mb": round(torch.cuda.max_memory_allocated() / 1e6, 1),
        }

    def _synth_sync(self, text: str, lang: str, speed: float, seed: int = -1) -> tuple[bytes, float, float]:
        assert self.tts is not None
        t0 = time.time()
        inputs = {
            "text": text,
            "text_lang": lang,
            "ref_audio_path": self.ref_path,
            "prompt_text": self.prompt_text,
            "prompt_lang": self.prompt_lang,
            "top_k": 5,
            "top_p": 1.0,
            "temperature": 1.0,
            "speed_factor": float(speed),
            "text_split_method": "cut5",
            "batch_size": 1,
            "seed": int(seed),
            "parallel_infer": True,
            "repetition_penalty": 1.35,
        }
        chunks = []
        sr = 32000
        for sr, audio in self.tts.run(inputs):
            arr = np.asarray(audio)
            if np.issubdtype(arr.dtype, np.integer):
                arr = arr.astype(np.float32) / 32768.0
            chunks.append(np.asarray(arr, dtype=np.float32).reshape(-1))
        if not chunks:
            raise RuntimeError("TTS generated empty audio")
        wav = np.concatenate(chunks) if len(chunks) > 1 else chunks[0]
        pk = float(np.abs(wav).max())
        if pk > 0:
            wav = (wav / pk) * 0.95

        buf = io.BytesIO()
        sf.write(buf, wav, sr, format="WAV", subtype="PCM_16")
        elapsed = time.time() - t0
        dur = len(wav) / sr
        return buf.getvalue(), elapsed, dur

    async def synthesize(self, raw_text: str, lang: str = "ja", speed: float = 1.0, seed: int = -1) -> tuple[bytes, str, str, float, float]:
        speech_text, eff_lang = extract_speech_text(raw_text, lang)
        if not speech_text:
            raise ValueError("Empty speakable text after cleaning")
        async with self.lock:
            wav_bytes, elapsed, dur = await asyncio.to_thread(
                self._synth_sync, speech_text, eff_lang, speed, seed
            )
        return wav_bytes, speech_text, eff_lang, elapsed, dur


engine = KanadeEngine()
app = FastAPI(title="Kanade Local Low-VRAM TTS Server", version="2.0")


class OpenAISpeechReq(BaseModel):
    model: str = "kzj-v2Pro"
    input: str
    voice: str = "ja"
    response_format: str = "wav"
    speed: float = 1.0


class SimpleTTSReq(BaseModel):
    text: str
    lang: str = "ja"
    speed: float = 1.0
    seed: int = -1


@app.on_event("startup")
def _on_startup():
    engine.load()


@app.get("/health")
def health():
    return JSONResponse({
        "status": "ok" if engine.ready else "loading",
        "ready": engine.ready,
        "load_sec": engine.load_sec,
        "voice": "kzj-v2Pro",
        "default_lang": engine.default_lang,
        "vram": engine.vram_stats(),
    })


@app.post("/v1/audio/speech")
async def openai_audio_speech(req: OpenAISpeechReq):
    if not engine.ready:
        raise HTTPException(status_code=503, detail="TTS engine still loading")
    req_lang = "zh" if str(req.voice).lower() in ("zh", "cn", "chinese") else "ja"
    try:
        wav_bytes, spoken, eff_lang, el, dur = await engine.synthesize(
            req.input, lang=req_lang, speed=req.speed or engine.default_speed
        )
    except Exception as e:
        print(f"[KanadeTTS] /v1/audio/speech error: {e}", flush=True)
        raise HTTPException(status_code=500, detail=str(e))
    vram = engine.vram_stats()
    print(
        f"[KanadeTTS] /v1/audio/speech lang={eff_lang} infer={el:.2f}s dur={dur:.2f}s "
        f"RTF={el/max(dur,1e-3):.2f} vram={vram['alloc_mb']}MB | text={spoken[:40]}",
        flush=True,
    )
    return Response(content=wav_bytes, media_type="audio/wav")


@app.post("/tts")
async def simple_tts(req: SimpleTTSReq):
    if not engine.ready:
        raise HTTPException(status_code=503, detail="TTS engine still loading")
    try:
        wav_bytes, spoken, eff_lang, el, dur = await engine.synthesize(
            req.text, lang=req.lang, speed=req.speed, seed=req.seed
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    print(
        f"[KanadeTTS] /tts lang={eff_lang} infer={el:.2f}s dur={dur:.2f}s | text={spoken[:40]}",
        flush=True,
    )
    return Response(content=wav_bytes, media_type="audio/wav")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9880)
    args = ap.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
