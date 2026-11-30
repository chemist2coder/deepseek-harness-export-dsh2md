#!/usr/bin/env python3
"""DSH2MD (pywebview) — экспорт чатов DeepSeek Harness в Markdown.

Веб-интерфейс (HTML/CSS/JS) в нативном окне + Python-бэкенд через pywebview.
Скруглённые углы, билингва RU/EN, зелёная тема (#7CB342 / #33691E).
Ядро (decompress/render_md/write_zip) идентично Tkinter-версии.
"""
from __future__ import annotations

import io
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

# --- авто-подхват зависимостей из соседней vendor-папки --------------------
_VENDOR = Path(__file__).resolve().parent.parent / "patentin" / "vendor"
if _VENDOR.exists():
    sys.path.insert(0, str(_VENDOR))

import zstandard  # noqa: E402
import webview  # noqa: E402

SKIP_PREFIXES = ("<system-reminder", "<goal_round", "<goal_complete", "Time sampled")


# ============================ ЯДРО ==========================================
def decompress(zstd_path: Path) -> str:
    """Распаковать session.v4.jsonl.zstd.

    DSH дописывает лог постепенно, поэтому файл может быть склейкой нескольких
    zstd-кадров (multi-frame). stream_reader читает все кадры подряд и собирает
    полный лог — склейка обрабатывается корректно.
    """
    dctx = zstandard.ZstdDecompressor()
    raw = Path(zstd_path).read_bytes()
    return dctx.stream_reader(io.BytesIO(raw)).read().decode("utf-8", "replace")


def count_zstd_frames(raw: bytes) -> int:
    """Приблизительное число zstd-кадров в файле (по magic-числу 0xFD2FB528)."""
    magic = b"\x28\xb5\x2f\xfd"
    return sum(1 for i in range(len(raw) - 3) if raw[i:i + 4] == magic)


def _extract_blocks(content, block_types) -> str:
    parts = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") in block_types and block.get("text"):
            parts.append(block["text"])
    return "\n\n".join(parts)


def _wrap_reasoning(s: str) -> str:
    return "<details>\n<summary>💭 Скрытые размышления</summary>\n\n" + s + "\n\n</details>"


def build_sections(text, include_text=True, include_reasoning=False):
    sections = []
    for ln in text.splitlines():
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        t = obj.get("type")
        if t == "user/message":
            if include_text:
                txt = _extract_blocks(obj.get("data", {}).get("content"), {"text"})
                if txt.strip() and not txt.strip().startswith(SKIP_PREFIXES):
                    sections.append(("## Пользователь", txt))
        elif t == "assistant/message":
            content = obj.get("data", {}).get("message", {}).get("content")
            if include_text:
                txt = _extract_blocks(content, {"text"})
                if txt.strip():
                    sections.append(("## Ассистент", txt))
            if include_reasoning:
                rsn = _extract_blocks(content, {"reasoning"})
                if rsn.strip():
                    sections.append(("## 💭 Размышления", _wrap_reasoning(rsn)))
    merged = []
    for h, b in sections:
        if merged and merged[-1][0] == h:
            merged[-1] = (h, merged[-1][1] + "\n\n" + b)
        else:
            merged.append((h, b))
    return merged


def get_title(text: str) -> str:
    title = ""
    for ln in text.splitlines():
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if obj.get("type") == "session/title":
            t = obj.get("data", {}).get("title", "")
            if t:
                title = t
    return title


def safe_filename(s: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:80] or "session"


def workspace_label(zstd_path: Path) -> str:
    raw = zstd_path.parent.parent.name
    s = raw.strip("-")
    s = re.sub(r"~([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r'[\\/:*?"<>|]+', "_", s)
    s = re.sub(r"\s+", " ", s).strip(" ._")
    return s or "workspace"


def render_md(zstd_path, include_text=True, include_reasoning=False):
    text = decompress(zstd_path)
    sections = build_sections(text, include_text, include_reasoning)
    if not sections:
        return None
    raw_title = get_title(text)
    base = safe_filename(raw_title) or zstd_path.parent.name
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{base}_{ts}.md"
    header = (
        "# Экспорт сессии DeepSeek Harness\n\n"
        f"> Заголовок: {raw_title or '(нет)'}\n"
        f"> Источник: `{zstd_path}`\n"
        f"> Экспортировано: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n---\n"
    )
    lines = [header]
    for h, b in sections:
        lines.append(h + "\n\n" + b + "\n\n---\n")
    return name, "\n".join(lines)


def write_zip(entries, out_dir, zip_basename):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{zip_basename}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in entries:
            z.writestr(name, content)
    return zip_path


def collect_zstd(src):
    src = Path(src)
    if src.is_file():
        return [src]
    if src.is_dir():
        return sorted(src.rglob("session.v4.jsonl.zstd"))
    return []


def config_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
    else:
        base = Path(__file__).resolve().parent
    return base / "DSH2MD_config.json"


def load_config() -> dict:
    try:
        return json.loads(config_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(cfg: dict) -> None:
    try:
        config_path().write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


# ============================ API (pywebview) ==============================
class Api:
    def pick_dir(self) -> str:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw()
        v = filedialog.askdirectory(title="Выберите папку")
        root.destroy()
        return v or ""

    def pick_file_or_dir(self) -> str:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw()
        v = filedialog.askdirectory(title="Выберите папку с сессиями")
        if not v:
            v = filedialog.askopenfilename(title="Или файл .zstd",
                                           filetypes=[("Zstandard", "*.zstd"), ("Все", "*.*")])
        root.destroy()
        return v or ""

    def scan(self, in_path: str):
        if not in_path:
            return []
        out = []
        for f in collect_zstd(in_path):
            try:
                title = get_title(decompress(f)) or f.parent.name
            except Exception:
                title = f.parent.name
            out.append({"path": str(f), "title": title,
                        "workspace": workspace_label(f), "uid": f.parent.name})
        return out

    def convert(self, in_path, uid, out_dir, include_text, include_reasoning, selected=None):
        files = collect_zstd(in_path)
        if uid:
            files = [f for f in files if uid.lower() in f.parent.name.lower()]
        if selected:
            sel = set(selected)
            files = [f for f in files if str(f) in sel]
        if not files:
            return {"ok": False, "error": "No session.v4.jsonl.zstd found."}

        entries, log = [], []
        for f in files:
            try:
                res = render_md(f, include_text=include_text, include_reasoning=include_reasoning)
                if res:
                    name, content = res
                    arcname = f"{workspace_label(f)}/{name}"
                    entries.append((arcname, content))
                    log.append("OK  " + arcname)
                else:
                    log.append("—   " + f.name + " (no text)")
            except Exception as e:
                log.append("ERROR  " + f.name + ": " + str(e))

        if not entries:
            return {"ok": False, "error": "No data to convert."}

        if len(entries) == 1:
            zip_base = Path(entries[0][0]).stem
        else:
            zip_base = "sessions_" + datetime.now().strftime("%Y%m%d_%H%M%S")
        zip_path = write_zip(entries, out_dir, zip_base)
        return {"ok": True, "zip": str(zip_path), "count": len(entries), "log": log}

    def load_config(self):
        return load_config()

    def save_config(self, cfg):
        save_config(cfg)
        return True

    def get_clipboard(self) -> str:
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
            try:
                return root.clipboard_get()
            except tk.TclError:
                return ""
            finally:
                root.destroy()
        except Exception:
            return ""

    def set_clipboard(self, text: str) -> bool:
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
            root.clipboard_clear()
            root.clipboard_append(str(text))
            root.update()
            root.destroy()
            return True
        except Exception:
            return False


# ============================ HTML =========================================
HTML = r"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  :root { --green:#7CB342; --green-dark:#33691E; --green-light:#F1F8E9; --text:#333; --muted:#777; --border:#ddd; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,'Segoe UI',sans-serif; font-size:13px; color:var(--text); background:#fff; }
  .header { position:relative; padding:16px 20px 8px; }
  .header h1 { margin:0; font-size:18px; color:var(--green-dark); font-weight:700; }
  .lang { position:absolute; top:16px; right:20px; }
  .lang span { cursor:pointer; padding:2px 8px; border-radius:4px; font-size:12px; color:#555; margin-left:4px; }
  .lang span.on { background:var(--green); color:#fff; font-weight:bold; }
  .card { background:#fff; border:1px solid var(--border); border-radius:10px; padding:16px 20px; margin:0 20px 12px; }
  .row { display:flex; align-items:center; gap:8px; margin-bottom:10px; }
  .row > label:first-child { width:210px; color:#555; }
  input[type=text] { flex:1; padding:8px 10px; border:1px solid var(--border); border-radius:8px; font-size:13px; outline:none; }
  input[type=text]:focus { border-color:var(--green); }
  .btn { border:none; border-radius:8px; padding:9px 16px; cursor:pointer; font-weight:500; font-size:13px; font-family:inherit; }
  .btn.green { background:var(--green); color:#fff; }
  .btn.green:hover { background:#689F38; }
  .btn.gray { background:#f0f0f0; color:#333; }
  .btn.gray:hover { background:#e0e0e0; }
  .dot { appearance:none; -webkit-appearance:none; width:18px; height:18px; border:2px solid var(--green);
         border-radius:50%; cursor:pointer; position:relative; vertical-align:middle; margin:0 6px 0 0; background:#fff; }
  .dot:checked::after { content:""; position:absolute; inset:3px; background:var(--green); border-radius:50%; }
  .opts { display:flex; flex-wrap:wrap; gap:18px; margin-top:4px; }
  .opts label { color:#555; display:flex; align-items:center; cursor:pointer; }
  .rm { width:auto !important; display:flex; align-items:center; cursor:pointer; color:#555; }
  .log { background:#fafafa; border:1px solid var(--border); border-radius:10px; padding:12px; margin:0 20px;
         height:240px; overflow-y:auto; font-family:Consolas,monospace; font-size:12px; white-space:pre-wrap; }
  .modal { display:none; position:fixed; inset:0; background:rgba(0,0,0,0.5); z-index:100; align-items:center; justify-content:center; }
  .modal.open { display:flex; }
  .modal .box { background:#fff; border-radius:10px; padding:20px; width:580px; max-height:82vh; overflow-y:auto; box-shadow:0 8px 30px rgba(0,0,0,0.2); }
  .modal h3 { margin:0 0 10px; color:var(--green-dark); }
  .ws { font-weight:700; color:var(--green-dark); margin:12px 0 4px; }
  .modal .item { display:flex; align-items:center; padding:3px 0 3px 18px; cursor:pointer; }
  .modal .foot { display:flex; justify-content:flex-end; gap:10px; margin-top:14px; }
  .ctxmenu { display:none; position:fixed; background:#fff; border:1px solid var(--border); border-radius:8px;
             box-shadow:0 4px 16px rgba(0,0,0,0.15); z-index:200; min-width:170px; padding:4px 0; }
  .ctx-item { padding:8px 14px; cursor:pointer; font-size:13px; color:#333; }
  .ctx-item:hover { background:#f0f0f0; }
</style>
</head>
<body>
  <div class="header">
    <h1 data-i18n="title">Экспорт чатов DeepSeek Harness в Markdown</h1>
    <div class="lang"><span id="lang-ru" class="on">RU</span><span id="lang-en">EN</span></div>
  </div>

  <div class="card">
    <div class="row">
      <label data-i18n="in">Вход (файл .zstd или папка)</label>
      <input type="text" id="in_path">
      <button class="btn gray" id="browse_in" data-i18n="browse">Обзор…</button>
      <label class="rm"><input type="checkbox" class="dot" id="remember_in"><span data-i18n="remember">Запомнить</span></label>
    </div>
    <div class="row">
      <label data-i18n="uid">UID сессии (опционально)</label>
      <input type="text" id="uid">
      <button class="btn gray" id="paste_uid" data-i18n="paste">Вставить</button>
    </div>
    <div class="row">
      <label data-i18n="out">Папка для .md</label>
      <input type="text" id="out_path">
      <button class="btn gray" id="browse_out" data-i18n="browse">Обзор…</button>
      <label class="rm"><input type="checkbox" class="dot" id="remember_out"><span data-i18n="remember">Запомнить</span></label>
    </div>
    <div class="opts">
      <label><input type="checkbox" class="dot" id="include_text" checked><span data-i18n="visible">Видимый текст</span></label>
      <label><input type="checkbox" class="dot" id="include_reasoning"><span data-i18n="reasoning">Скрытые размышления (reasoning)</span></label>
    </div>
    <div style="display:flex;justify-content:flex-end;margin-top:8px">
      <button class="btn green" id="convert" data-i18n="convert">Конвертировать</button>
    </div>
  </div>

  <div class="log" id="log"></div>

  <div class="modal" id="modal">
    <div class="box">
      <h3 data-i18n="select_title">Выберите чаты</h3>
      <div id="modal_list"></div>
      <div class="foot">
        <button class="btn gray" id="modal_cancel" data-i18n="cancel">Отмена</button>
        <button class="btn green" id="modal_ok" data-i18n="select_ok">Конвертировать выбранные</button>
      </div>
    </div>
  </div>

  <div class="ctxmenu" id="ctxmenu">
    <div class="ctx-item" id="ctx-paste" data-i18n="paste">Вставить</div>
    <div class="ctx-item" id="ctx-copy" data-i18n="copy">Копировать</div>
    <div class="ctx-item" id="ctx-cut" data-i18n="cut">Вырезать</div>
    <div class="ctx-item" id="ctx-selall" data-i18n="selall">Выделить всё</div>
  </div>

<script>
const I = {
  ru: { title:'Экспорт чатов DeepSeek Harness в Markdown', in:'Вход (файл .zstd или папка)', uid:'UID сессии (опционально)',
        out:'Папка для .md', browse:'Обзор…', paste:'Вставить', remember:'Запомнить',
        visible:'Видимый текст', reasoning:'Скрытые размышления (reasoning)', convert:'Конвертировать',
        select_title:'Выберите чаты', select_ok:'Конвертировать выбранные', cancel:'Отмена',
        found:'Найдено сессий — ', uid_found:'UID найден → чат: ', uid_not:'UID не найден: ',
        done:'Готово: ', zip_at:' → ', canceled:'Отменено: ничего не выбрано.', nodata:'Нет данных для конвертации.',
        many:'много сессий — укажите UID или нажмите «Конвертировать» для выбора',
        err_input:'Укажите вход', err_clipboard:'Не удалось прочитать буфер обмена',
        copy:'Копировать', cut:'Вырезать', selall:'Выделить всё' },
  en: { title:'DeepSeek Harness chat export to Markdown', in:'Input (.zstd file or folder)', uid:'Session UID (optional)',
        out:'Output folder', browse:'Browse…', paste:'Paste', remember:'Remember',
        visible:'Visible text', reasoning:'Hidden reasoning', convert:'Convert',
        select_title:'Select chats', select_ok:'Convert selected', cancel:'Cancel',
        found:'Found sessions — ', uid_found:'UID found → chat: ', uid_not:'UID not found: ',
        done:'Done: ', zip_at:' → ', canceled:'Cancelled: nothing selected.', nodata:'No data to convert.',
        many:'many sessions — enter UID or click Convert to select',
        err_input:'Specify input', err_clipboard:'Could not read clipboard',
        copy:'Copy', cut:'Cut', selall:'Select all' }
};
let lang = 'ru';
function t(k){ return (I[lang] && I[lang][k]) || k }
function applyI18n(){ document.querySelectorAll('[data-i18n]').forEach(function(el){ el.textContent=t(el.getAttribute('data-i18n')); }); }
function log(s){ const l=document.getElementById('log'); l.textContent += s + "\n"; l.scrollTop = l.scrollHeight; }
function clearLog(){ document.getElementById('log').textContent=''; }

function getSel(){ return {
  in_path: document.getElementById('in_path').value.trim(),
  uid: document.getElementById('uid').value.trim(),
  out_path: document.getElementById('out_path').value.trim(),
  remember_in: document.getElementById('remember_in').checked,
  remember_out: document.getElementById('remember_out').checked,
  include_text: document.getElementById('include_text').checked,
  include_reasoning: document.getElementById('include_reasoning').checked,
}; }

async function onInputChanged(){
  const s = getSel();
  if(!s.in_path) return;
  const list = await pywebview.api.scan(s.in_path);
  clearLog();
  log(t('found') + list.length);
  if(list.length <= 10){
    for(const x of list) log('  • ' + (x.title || x.uid));
  } else {
    log('  (' + t('many') + ')');
  }
  if(s.uid){
    const m = list.filter(x => x.uid.toLowerCase().includes(s.uid.toLowerCase()));
    if(m.length) log(t('uid_found') + (m[0].title || m[0].uid));
    else log(t('uid_not') + s.uid);
  }
}

let pendingList = [];
function showModal(list){
  pendingList = list;
  const box = document.getElementById('modal_list'); box.innerHTML='';
  const byWs = {};
  for(const x of list){ (byWs[x.workspace]=byWs[x.workspace]||[]).push(x); }
  for(const ws in byWs){
    const h = document.createElement('div'); h.className='ws'; h.textContent='📁 '+ws; box.appendChild(h);
    for(const x of byWs[ws]){
      const it = document.createElement('label'); it.className='item';
      it.innerHTML = '<input type="checkbox" class="dot" value="'+x.path+'"><span>'+x.title+'</span>';
      box.appendChild(it);
    }
  }
  document.getElementById('modal').classList.add('open');
}

async function doConvert(selected){
  const s = getSel();
  const res = await pywebview.api.convert(s.in_path, s.uid, s.out_path, s.include_text, s.include_reasoning, selected||null);
  if(res.ok){
    clearLog();
    (res.log||[]).forEach(l=>log(l));
    log(t('done') + res.count + t('zip_at') + res.zip);
  } else {
    log(res.error || 'Error');
  }
}

document.getElementById('convert').onclick = async function(){
  const s = getSel();
  if(!s.in_path){ alert(t('err_input')); return; }
  const out = s.out_path || s.in_path;
  document.getElementById('out_path').value = out;
  const list = await pywebview.api.scan(s.in_path);
  let files = list;
  if(s.uid){ files = list.filter(x => x.uid.toLowerCase().includes(s.uid.toLowerCase())); }
  if(!s.uid && files.length > 1){ showModal(files); return; }
  await doConvert(files.map(x=>x.path));
};

document.getElementById('modal_ok').onclick = function(){
  const sel = [...document.querySelectorAll('#modal_list .dot:checked')].map(c=>c.value);
  document.getElementById('modal').classList.remove('open');
  if(!sel.length){ log(t('canceled')); return; }
  doConvert(sel);
};
document.getElementById('modal_cancel').onclick = function(){
  document.getElementById('modal').classList.remove('open');
  log(t('canceled'));
};

document.getElementById('browse_in').onclick = async function(){
  const v = await pywebview.api.pick_file_or_dir();
  if(v){ document.getElementById('in_path').value = v; onInputChanged(); }
};
document.getElementById('browse_out').onclick = async function(){
  const v = await pywebview.api.pick_dir();
  if(v) document.getElementById('out_path').value = v;
};
async function pasteInto(inp){
  try {
    const txt = await pywebview.api.get_clipboard();
    if(txt){
      var s = (inp.selectionStart !== null && inp.selectionStart !== undefined) ? inp.selectionStart : inp.value.length;
      var en = (inp.selectionEnd !== null && inp.selectionEnd !== undefined) ? inp.selectionEnd : s;
      inp.value = inp.value.slice(0, s) + txt + inp.value.slice(en);
      inp.focus();
    }
  } catch(e){}
}

document.getElementById('paste_uid').onclick = async function(){
  await pasteInto(document.getElementById('uid'));
  onInputChanged();
};

// контекстное меню (правый клик)
let ctxTarget = null;
const ctxMenu = document.getElementById('ctxmenu');
function showCtx(x, y, inp){
  ctxTarget = inp;
  ctxMenu.style.display = 'block';
  ctxMenu.style.left = x + 'px';
  ctxMenu.style.top = y + 'px';
}
function hideCtx(){ ctxMenu.style.display = 'none'; ctxTarget = null; }

document.querySelectorAll('input[type=text]').forEach(function(inp){
  inp.addEventListener('contextmenu', function(e){
    e.preventDefault();
    showCtx(e.clientX, e.clientY, inp);
  });
});
document.addEventListener('click', hideCtx);

document.getElementById('ctx-paste').onclick = function(){ if(ctxTarget){ pasteInto(ctxTarget); } hideCtx(); };
document.getElementById('ctx-copy').onclick = function(){
  if(ctxTarget && ctxTarget.selectionStart !== null && ctxTarget.selectionStart !== ctxTarget.selectionEnd){
    pywebview.api.set_clipboard(ctxTarget.value.slice(ctxTarget.selectionStart, ctxTarget.selectionEnd));
  }
  hideCtx();
};
document.getElementById('ctx-cut').onclick = function(){
  if(ctxTarget && ctxTarget.selectionStart !== null && ctxTarget.selectionStart !== ctxTarget.selectionEnd){
    var s = ctxTarget.selectionStart, en = ctxTarget.selectionEnd;
    pywebview.api.set_clipboard(ctxTarget.value.slice(s, en));
    ctxTarget.value = ctxTarget.value.slice(0, s) + ctxTarget.value.slice(en);
  }
  hideCtx();
};
document.getElementById('ctx-selall').onclick = function(){ if(ctxTarget){ ctxTarget.select(); } hideCtx(); };
document.getElementById('in_path').addEventListener('change', onInputChanged);
document.getElementById('uid').addEventListener('input', onInputChanged);

document.getElementById('lang-ru').onclick = function(){ lang='ru'; applyI18n(); document.getElementById('lang-ru').classList.add('on'); document.getElementById('lang-en').classList.remove('on'); };
document.getElementById('lang-en').onclick = function(){ lang='en'; applyI18n(); document.getElementById('lang-en').classList.add('on'); document.getElementById('lang-ru').classList.remove('on'); };

window.addEventListener('pywebviewready', async function(){
  const cfg = await pywebview.api.load_config();
  if(cfg.in_path) document.getElementById('in_path').value = cfg.in_path;
  if(cfg.out_path) document.getElementById('out_path').value = cfg.out_path;
  document.getElementById('remember_in').checked = !!cfg.remember_in;
  document.getElementById('remember_out').checked = !!cfg.remember_out;
  if(cfg.in_path) onInputChanged();
});

function saveState(){
  const s = getSel();
  pywebview.api.save_config({
    in_path: s.remember_in ? s.in_path : '',
    out_path: s.remember_out ? s.out_path : '',
    remember_in: s.remember_in, remember_out: s.remember_out
  });
}

// сохранять состояние сразу при изменениях (beforeunload в webview ненадёжен)
['in_path','out_path','remember_in','remember_out'].forEach(function(id){
  document.getElementById(id).addEventListener('change', saveState);
});

window.addEventListener('beforeunload', saveState);
</script>
</body>
</html>
"""


def main() -> None:
    api = Api()
    webview.create_window("DSH2MD", html=HTML, js_api=api,
                          width=840, height=640, min_size=(640, 480))
    webview.start()


if __name__ == "__main__":
    main()
