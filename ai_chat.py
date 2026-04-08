#!/usr/bin/env python3
# gemini_chat.py  -  Gemini/DeepSeek chat UI for a-Shell (iOS)
# Usage: python3 ~/Documents/gemini_chat.py

import sys, os, json, threading, time, urllib.request, urllib.error
import ctypes, ctypes.util

GREEN  = "\033[92m"; YELLOW = "\033[93m"; RED = "\033[91m"
BOLD   = "\033[1m";  RESET  = "\033[0m"

# API Providers
PROVIDERS = [
    "Gemini",
    "DeepSeek",
]

# Gemini Models
GEMINI_MODELS = [
    ("gemini-2.5-flash",      "2.5 Flash"),
    ("gemini-2.5-flash-lite", "2.5 Flash Lite"),
    ("gemini-2.5-pro",        "2.5 Pro"),
    ("gemini-1.5-flash",      "1.5 Flash (legacy)"),
]

# DeepSeek Models
DEEPSEEK_MODELS = [
    ("deepseek-chat",           "DeepSeek-V3 (Chat)"),
    ("deepseek-reasoner",       "DeepSeek-R1 (Reasoner)"),
    ("deepseek-coder",          "DeepSeek-Coder"),
]

# -- ObjC / UIKit bridge -------------------------------------------------------

ctypes.cdll.LoadLibrary(ctypes.util.find_library("UIKit"))
_objc    = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
_msgsend = ctypes.cast(_objc.objc_msgSend, ctypes.c_void_p).value

def _sel(name):
    f = _objc.sel_registerName
    f.restype  = ctypes.c_void_p
    f.argtypes = [ctypes.c_char_p]
    return f(name.encode())

def _cls(name):
    f = _objc.objc_getClass
    f.restype  = ctypes.c_void_p
    f.argtypes = [ctypes.c_char_p]
    return f(name.encode())

class CGRect(ctypes.Structure):
    _fields_ = [("x",ctypes.c_double),("y",ctypes.c_double),
                ("w",ctypes.c_double),("h",ctypes.c_double)]

class CGSize(ctypes.Structure):
    _fields_ = [("w",ctypes.c_double),("h",ctypes.c_double)]

def _vp(obj, s):
    return ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p)(_msgsend)(obj,_sel(s))

def _none_vp(obj, s, a):
    ctypes.CFUNCTYPE(None,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p)(_msgsend)(obj,_sel(s),a)

def _none_long(obj, s, a):
    ctypes.CFUNCTYPE(None,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_long)(_msgsend)(obj,_sel(s),a)

def _none_d(obj, s, a):
    ctypes.CFUNCTYPE(None,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_double)(_msgsend)(obj,_sel(s),float(a))

def _none_bool(obj, s, a):
    ctypes.CFUNCTYPE(None,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_bool)(_msgsend)(obj,_sel(s),a)

def _vp_rect(obj, s, x, y, w, h):
    return ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,CGRect)(_msgsend)(obj,_sel(s),CGRect(x,y,w,h))

def _vp_d(obj, s, a):
    return ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_double)(_msgsend)(obj,_sel(s),float(a))

def _vp_dddd(obj, s, a,b,c,d):
    return ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,
        ctypes.c_double,ctypes.c_double,ctypes.c_double,ctypes.c_double)(_msgsend)(obj,_sel(s),float(a),float(b),float(c),float(d))

def _vp_vp_bool_vp(obj, s, a, b, c):
    return ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,
        ctypes.c_void_p,ctypes.c_bool,ctypes.c_void_p)(_msgsend)(obj,_sel(s),a,b,c)

def _get_rect(obj, s):
    return ctypes.CFUNCTYPE(CGRect,ctypes.c_void_p,ctypes.c_void_p)(_msgsend)(obj,_sel(s))

_bufs = []
def nsstr(text):
    buf = ctypes.create_string_buffer(text.encode("utf-8"))
    _bufs.append(buf)
    f = ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_char_p)(_msgsend)
    return f(_vp(_cls("NSString"),"alloc"), _sel("initWithUTF8String:"), buf)

def ns_get_string(ns_text):
    if not ns_text:
        return ""
    utf8_fn = ctypes.CFUNCTYPE(ctypes.c_char_p,ctypes.c_void_p,ctypes.c_void_p)(_msgsend)
    raw = utf8_fn(ns_text, _sel("UTF8String"))
    return raw.decode("utf-8", errors="replace").strip() if raw else ""

def color(r,g,b,a=1.0):
    return _vp_dddd(_cls("UIColor"),"colorWithRed:green:blue:alpha:",r/255,g/255,b/255,a)

def font(size, bold=False):
    return _vp_d(_cls("UIFont"), "boldSystemFontOfSize:" if bold else "systemFontOfSize:", size)

def corner(view, r):
    layer = _vp(view,"layer")
    _none_d(layer,"setCornerRadius:",r)
    _none_bool(layer,"setMasksToBounds:",True)

def new_view(x,y,w,h,r,g,b):
    v = _vp_rect(_vp(_cls("UIView"),"alloc"),"initWithFrame:",x,y,w,h)
    _none_vp(v,"setBackgroundColor:",color(r,g,b))
    return v

def new_label(x,y,w,h,size,bold=False):
    lbl = _vp_rect(_vp(_cls("UILabel"),"alloc"),"initWithFrame:",x,y,w,h)
    _none_vp(lbl,"setFont:",font(size,bold))
    _none_vp(lbl,"setBackgroundColor:",_vp(_cls("UIColor"),"clearColor"))
    _none_long(lbl,"setNumberOfLines:",0)
    return lbl

def set_text(lbl, text, r, g, b, align=0):
    _none_vp(lbl,"setText:",nsstr(text))
    _none_vp(lbl,"setTextColor:",color(r,g,b))
    _none_long(lbl,"setTextAlignment:",align)

def new_textfield(x,y,w,h,placeholder,size=13,secure=False):
    tf = _vp_rect(_vp(_cls("UITextField"),"alloc"),"initWithFrame:",x,y,w,h)
    _none_vp(tf,"setBackgroundColor:",_vp(_cls("UIColor"),"clearColor"))
    _none_vp(tf,"setFont:",font(size))
    _none_vp(tf,"setTextColor:",color(201,209,217))
    _none_vp(tf,"setPlaceholder:",nsstr(placeholder))
    _none_long(tf,"setAutocorrectionType:",1)
    _none_long(tf,"setAutocapitalizationType:",0)
    _none_long(tf,"setSpellCheckingType:",2)
    _none_bool(tf,"setSecureTextEntry:",secure)
    pad = _vp_rect(_vp(_cls("UIView"),"alloc"),"initWithFrame:",0,0,10,h)
    _none_vp(tf,"setLeftView:",pad)
    _none_long(tf,"setLeftViewMode:",1)
    return tf

def new_scrollview(x,y,w,h):
    sv = _vp_rect(_vp(_cls("UIScrollView"),"alloc"),"initWithFrame:",x,y,w,h)
    _none_vp(sv,"setBackgroundColor:",_vp(_cls("UIColor"),"clearColor"))
    _none_bool(sv,"setShowsVerticalScrollIndicator:",True)
    _none_bool(sv,"setShowsHorizontalScrollIndicator:",False)
    _none_bool(sv,"setBounces:",True)
    return sv

def sv_set_content_size(sv, w, h):
    ctypes.CFUNCTYPE(None,ctypes.c_void_p,ctypes.c_void_p,CGSize)(_msgsend)(
        sv, _sel("setContentSize:"), CGSize(w,h))

def sv_scroll_to_bottom(sv, content_h, view_h):
    offset_y = max(0.0, content_h - view_h)
    ctypes.CFUNCTYPE(None,ctypes.c_void_p,ctypes.c_void_p,CGRect,ctypes.c_bool)(_msgsend)(
        sv, _sel("scrollRectToVisible:animated:"),
        CGRect(0, offset_y, 10, view_h), True)

# -- libdispatch ---------------------------------------------------------------

_libdispatch = ctypes.cdll.LoadLibrary("/usr/lib/system/libdispatch.dylib")
_main_q_addr = ctypes.addressof(ctypes.c_void_p.in_dll(_libdispatch,"_dispatch_main_q"))
_libdispatch.dispatch_async_f.restype  = None
_libdispatch.dispatch_async_f.argtypes = [ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]

_DISPATCH_FN = ctypes.CFUNCTYPE(None, ctypes.c_void_p)
_dispatch_callbacks = []

def dispatch_main(fn):
    cb = _DISPATCH_FN(lambda ctx: fn())
    _dispatch_callbacks.append(cb)
    _libdispatch.dispatch_async_f(
        ctypes.c_void_p(_main_q_addr), None,
        ctypes.cast(cb, ctypes.c_void_p))

# -- App state -----------------------------------------------------------------

_state = {
    "api_key":     "",
    "provider":    0,  # 0: Gemini, 1: DeepSeek
    "model_index": 0,
    "history":     [],
    "busy":        False,
}
_ui = {}

# -- Safety limits -------------------------------------------------------------
MAX_TOOL_ROUNDS      = 5
MAX_TOOL_OUTPUT_CHARS = 3000
MAX_FILE_READ_CHARS  = 10000
MAX_CMD_OUTPUT_CHARS = 3000
MAX_CONTENTS_CHARS   = 60000
MAX_TOKENS_ESTIMATE  = 40000

# -- Shell tools ---------------------------------------------------------------

import subprocess, shlex

def _tool_read_file(path):
    try:
        path = os.path.expanduser(path)
        with open(path, "r", errors="replace") as f:
            content = f.read()
        if len(content) > MAX_FILE_READ_CHARS:
            content = content[:MAX_FILE_READ_CHARS] + f"\n\n[...truncated, file is {len(content)} chars total]"
        return content
    except Exception as e:
        return f"ERROR: {e}"

def _tool_write_file(path, content):
    try:
        path = os.path.expanduser(path)
        os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
        with open(path, "w") as f:
            f.write(content)
        return f"OK: wrote {len(content)} chars to {path}"
    except Exception as e:
        return f"ERROR: {e}"

def _tool_list_directory(path="."):
    try:
        path = os.path.expanduser(path)
        entries = []
        for name in sorted(os.listdir(path)):
            full = os.path.join(path, name)
            if os.path.isdir(full):
                entries.append(f"[DIR]  {name}/")
            else:
                try:
                    size = os.path.getsize(full)
                    entries.append(f"[FILE] {name}  ({size} bytes)")
                except Exception:
                    entries.append(f"[FILE] {name}")
        return "\n".join(entries) if entries else "(empty directory)"
    except Exception as e:
        return f"ERROR: {e}"

def _tool_run_command(command):
    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True,
            timeout=30, cwd=os.path.expanduser("~")
        )
        out = result.stdout or ""
        err = result.stderr or ""
        combined = ""
        if out:
            combined += out
        if err:
            combined += ("\n" if combined else "") + "[stderr]\n" + err
        combined = combined.strip()
        if not combined:
            combined = f"(exit code {result.returncode}, no output)"
        if len(combined) > MAX_CMD_OUTPUT_CHARS:
            combined = combined[:MAX_CMD_OUTPUT_CHARS] + "\n[...truncated]"
        return combined
    except subprocess.TimeoutExpired:
        return "ERROR: command timed out after 30 seconds"
    except Exception as e:
        return f"ERROR: {e}"

def _dispatch_tool(name, args):
    """Execute a tool call and return the result string."""
    if name == "read_file":
        result = _tool_read_file(args.get("path", ""))
    elif name == "write_file":
        result = _tool_write_file(args.get("path", ""), args.get("content", ""))
    elif name == "list_directory":
        result = _tool_list_directory(args.get("path", "."))
    elif name == "run_command":
        result = _tool_run_command(args.get("command", ""))
    else:
        result = f"ERROR: unknown tool '{name}'"

    if len(result) > MAX_TOOL_OUTPUT_CHARS:
        result = result[:MAX_TOOL_OUTPUT_CHARS] + "\n[...truncated by safety limit]"
    return result

# Tool declarations sent to Gemini
TOOL_DECLARATIONS = [{
    "functionDeclarations": [
        {
            "name": "read_file",
            "description": (
                "Read the full contents of a file on the device. "
                "Use ~ for the home directory. "
                "Returns the file text, or an error message."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "path": {"type": "STRING", "description": "Absolute or ~ path to the file"}
                },
                "required": ["path"]
            }
        },
        {
            "name": "write_file",
            "description": (
                "Write text content to a file, creating it (and any parent directories) if needed. "
                "Overwrites existing files. Use ~ for the home directory."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "path":    {"type": "STRING", "description": "Absolute or ~ path to the file"},
                    "content": {"type": "STRING", "description": "Text content to write"}
                },
                "required": ["path", "content"]
            }
        },
        {
            "name": "list_directory",
            "description": (
                "List the files and subdirectories inside a directory. "
                "Defaults to the home directory if path is omitted."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "path": {"type": "STRING", "description": "Directory path (default: ~)"}
                },
                "required": []
            }
        },
        {
            "name": "run_command",
            "description": (
                "Run a shell command in a-Shell and return its stdout+stderr. "
                "Commands run with the home directory as cwd. "
                "Supports all a-Shell built-ins: ls, cat, grep, sed, awk, python3, clang, "
                "curl, git, pip, etc. Timeout: 30 seconds. "
                "Keep commands targeted — avoid commands that produce very large output "
                "(e.g. recursive find, cat on large files)."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "command": {"type": "STRING", "description": "Shell command to execute"}
                },
                "required": ["command"]
            }
        }
    ]
}]

SYSTEM_PROMPT = (
    "You are a helpful AI assistant running inside a-Shell on iOS. "
    "You have access to the device filesystem and terminal via tools. "
    "Use read_file, write_file, list_directory, and run_command when a task requires it. "
    "Prefer targeted, specific commands over broad ones that produce large output. "
    "Be concise and efficient with tool use — use only as many tool calls as necessary."
)

# -- Gemini API ----------------------------------------------------------------

def _estimate_tokens(contents):
    """Rough token estimate: ~4 chars per token."""
    return sum(len(json.dumps(c)) for c in contents) // 4

def _trim_contents(contents):
    """
    Drop old turns from the middle of the contents list if the payload is too
    large, always keeping the first user turn and the most recent turns.
    Returns the (possibly trimmed) list and a bool indicating if trimming occurred.
    """
    total = sum(len(json.dumps(c)) for c in contents)
    trimmed = False
    while total > MAX_CONTENTS_CHARS and len(contents) > 2:
        removed = contents.pop(1)
        total -= len(json.dumps(removed))
        trimmed = True
    return contents, trimmed

def _gemini_post(api_key, model_id, contents, status_cb=None):
    """Single POST to Gemini. Returns (data_dict, error_str)."""
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model_id}:generateContent?key={api_key}")
    body_obj = {
        "contents": contents,
        "tools": TOOL_DECLARATIONS,
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "generationConfig": {
            "temperature":     1.0,
            "maxOutputTokens": 8192,
            "thinkingConfig":  {"thinkingBudget": 0},
        },
    }
    payload = json.dumps(body_obj).encode()
    RETRYABLE = {429, 500, 502, 503, 504}
    MAX_RETRIES = 4
    for attempt in range(MAX_RETRIES):
        req = urllib.request.Request(url, data=payload,
                  headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read()), None
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                err_obj = json.loads(body)["error"]
                code = err_obj.get("code", e.code)
                msg  = err_obj.get("message", body[:200])
            except Exception:
                code = e.code; msg = body[:200]
            if code in RETRYABLE and attempt < MAX_RETRIES - 1:
                wait = (2 ** attempt) + (attempt * 0.5)
                label = "Rate limited" if code == 429 else f"Server busy ({code})"
                if status_cb:
                    status_cb(f"{label}, retrying in {wait:.0f}s… ({attempt+1}/{MAX_RETRIES})", 255, 200, 0)
                time.sleep(wait); continue
            if code == 429:
                return None, ("Rate limit hit after retries. Free tier: ~10 req/min, ~250 req/day. "
                              "Try 2.5 Flash Lite or wait a minute.")
            elif code == 404:
                return None, f"Model '{model_id}' not found — may be deprecated. Switch models."
            elif code in (401, 403):
                return None, f"API key rejected (HTTP {code}). Check your key."
            elif code in (500, 502, 503, 504):
                return None, f"Gemini server error ({code}) after {MAX_RETRIES} retries."
            else:
                return None, f"HTTP {code}: {msg[:150]}"
        except Exception as e:
            return None, str(e)
    return None, "Max retries reached"

# -- DeepSeek API --------------------------------------------------------------

def _deepseek_post(api_key, model_id, messages, status_cb=None):
    """Single POST to DeepSeek API. Returns (response_text, error_str)."""
    url = "https://api.deepseek.com/v1/chat/completions"
    
    # Convert our internal format to DeepSeek's format
    deepseek_messages = []
    for msg in messages:
        role = msg.get("role", "user")
        parts = msg.get("parts", [])
        if parts and "text" in parts[0]:
            deepseek_messages.append({
                "role": role,
                "content": parts[0]["text"]
            })
        elif parts and "functionResponse" in parts[0]:
            # Handle tool responses for DeepSeek
            deepseek_messages.append({
                "role": "tool",
                "content": parts[0]["functionResponse"]["response"]["output"],
                "tool_call_id": parts[0]["functionResponse"]["name"]
            })
    
    body_obj = {
        "model": model_id,
        "messages": deepseek_messages,
        "temperature": 1.0,
        "max_tokens": 8192,
        "stream": False
    }
    
    # Add system prompt as first message
    body_obj["messages"].insert(0, {
        "role": "system",
        "content": SYSTEM_PROMPT
    })
    
    payload = json.dumps(body_obj).encode()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    
    RETRYABLE = {429, 500, 502, 503, 504}
    MAX_RETRIES = 4
    
    for attempt in range(MAX_RETRIES):
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
                # Extract the response text from DeepSeek's response format
                if "choices" in data and len(data["choices"]) > 0:
                    message = data["choices"][0].get("message", {})
                    content = message.get("content", "")
                    return content, None
                else:
                    return None, f"Unexpected DeepSeek response format: {data}"
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                err_obj = json.loads(body)
                code = e.code
                msg = err_obj.get("error", {}).get("message", body[:200])
            except Exception:
                code = e.code
                msg = body[:200]
            
            if code in RETRYABLE and attempt < MAX_RETRIES - 1:
                wait = (2 ** attempt) + (attempt * 0.5)
                label = "Rate limited" if code == 429 else f"Server busy ({code})"
                if status_cb:
                    status_cb(f"{label}, retrying in {wait:.0f}s… ({attempt+1}/{MAX_RETRIES})", 255, 200, 0)
                time.sleep(wait)
                continue
            elif code == 401:
                return None, "DeepSeek API key rejected. Check your key."
            elif code == 429:
                return None, "DeepSeek rate limit hit. Please wait a moment and try again."
            else:
                return None, f"DeepSeek API error (HTTP {code}): {msg[:150]}"
        except Exception as e:
            return None, f"DeepSeek API error: {str(e)}"
    
    return None, "Max retries reached for DeepSeek API"

def _call_deepseek(user_text):
    """Call DeepSeek API with the conversation history."""
    model_id = DEEPSEEK_MODELS[_state["model_index"]][0]
    api_key = _state["api_key"].strip()
    
    if not api_key:
        return None, "No DeepSeek API key set"
    
    # Build messages from history
    messages = []
    for turn in _state["history"]:
        role = "user" if turn["role"] == "user" else "assistant"
        messages.append({
            "role": role,
            "parts": [{"text": turn["text"]}]
        })
    
    # Add current user message
    messages.append({
        "role": "user",
        "parts": [{"text": user_text}]
    })
    
    # For DeepSeek, we'll make a direct call (no tool support yet)
    # DeepSeek doesn't have native function calling like Gemini, so we'll
    # use the text-only mode for simplicity
    
    _set_status(f"Calling DeepSeek {model_id}...", 88, 166, 255)
    
    # For now, we'll use text-only mode
    # Convert messages to DeepSeek's format
    deepseek_messages = []
    for msg in messages:
        role = "user" if msg["role"] == "user" else "assistant"
        text = msg["parts"][0]["text"] if msg["parts"] else ""
        deepseek_messages.append({
            "role": role,
            "content": text
        })
    
    # Add system prompt
    deepseek_messages.insert(0, {
        "role": "system",
        "content": SYSTEM_PROMPT + "\n\nNote: You don't have direct filesystem access in this DeepSeek version. Respond helpfully with text only."
    })
    
    # Make API call
    url = "https://api.deepseek.com/v1/chat/completions"
    body_obj = {
        "model": model_id,
        "messages": deepseek_messages,
        "temperature": 1.0,
        "max_tokens": 8192,
        "stream": False
    }
    
    payload = json.dumps(body_obj).encode()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    
    RETRYABLE = {429, 500, 502, 503, 504}
    MAX_RETRIES = 4
    
    for attempt in range(MAX_RETRIES):
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
                if "choices" in data and len(data["choices"]) > 0:
                    content = data["choices"][0].get("message", {}).get("content", "")
                    return content.strip(), None
                else:
                    return None, f"Unexpected DeepSeek response format"
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                err_obj = json.loads(body)
                code = e.code
                msg = err_obj.get("error", {}).get("message", body[:200])
            except Exception:
                code = e.code
                msg = body[:200]
            
            if code in RETRYABLE and attempt < MAX_RETRIES - 1:
                wait = (2 ** attempt) + (attempt * 0.5)
                label = "Rate limited" if code == 429 else f"Server busy ({code})"
                _set_status(f"{label}, retrying in {wait:.0f}s…", 255, 200, 0)
                time.sleep(wait)
                continue
            elif code == 401:
                return None, "DeepSeek API key rejected. Check your key."
            elif code == 429:
                return None, "DeepSeek rate limit hit. Please wait a moment."
            else:
                return None, f"DeepSeek error (HTTP {code}): {msg[:150]}"
        except Exception as e:
            return None, f"DeepSeek error: {str(e)}"
    
    return None, "Max retries reached"

def _call_gemini(user_text):
    model_id = GEMINI_MODELS[_state["model_index"]][0]
    api_key  = _state["api_key"].strip()
    if not api_key:
        return None, "No API key set"

    # Build contents from committed history + new user turn
    contents = []
    for turn in _state["history"]:
        role = "user" if turn["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": turn["text"]}]})
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    # Pre-flight token estimate check
    estimated = _estimate_tokens(contents)
    if estimated > MAX_TOKENS_ESTIMATE:
        return None, (
            f"Context too large (~{estimated:,} tokens). "
            "Clear history (✕ button) and try again."
        )

    tool_log = []   # collect tool activity to surface in the bubble

    for round_num in range(MAX_TOOL_ROUNDS):
        # Trim contents if they've grown too large from tool results
        contents, was_trimmed = _trim_contents(contents)
        if was_trimmed:
            print(f"{YELLOW}[Safety] Contents trimmed to stay under {MAX_CONTENTS_CHARS} chars{RESET}")

        # Final token check before each API call
        estimated = _estimate_tokens(contents)
        if estimated > MAX_TOKENS_ESTIMATE:
            return None, (
                f"Request grew too large (~{estimated:,} tokens) during tool use. "
                "Clear history and try a more targeted request."
            )

        data, err = _gemini_post(api_key, model_id, contents, status_cb=_set_status)
        if err:
            return None, err

        candidates = data.get("candidates", [])
        if not candidates:
            reason = data.get("promptFeedback", {}).get("blockReason", "unknown")
            return None, f"Request blocked by API (reason: {reason})"

        candidate  = candidates[0]
        parts      = candidate.get("content", {}).get("parts", [])
        finish     = candidate.get("finishReason", "")

        # Separate text parts from function-call parts
        text_parts  = [p.get("text", "") for p in parts if "text" in p]
        func_calls  = [p["functionCall"] for p in parts if "functionCall" in p]

        if not func_calls:
            # No tool calls — this is the final answer
            reply = "".join(text_parts).strip()
            if tool_log:
                summary = "\n".join(tool_log)
                reply = f"[Tools used]\n{summary}\n\n{reply}" if reply else f"[Tools used]\n{summary}"
            if not reply:
                return None, "API returned an empty response. Try again."
            return reply, None

        # --- Handle tool calls ---
        # Add the model's turn (with function calls) to contents
        contents.append({"role": "model", "parts": parts})

        # Execute each tool and collect results
        tool_response_parts = []
        for fc in func_calls:
            name = fc.get("name", "")
            args = fc.get("args", {})
            _set_status(f"Running tool: {name}…", 200, 160, 80)
            result = _dispatch_tool(name, args)

            # Build a short log entry
            arg_summary = ", ".join(f"{k}={repr(v)[:60]}" for k, v in args.items())
            log_line = f"  • {name}({arg_summary})"
            result_preview = result[:80].replace("\n", " ")
            if len(result) > 80:
                result_preview += "…"
            log_line += f"\n    → {result_preview}"
            tool_log.append(log_line)

            tool_response_parts.append({
                "functionResponse": {
                    "name": name,
                    "response": {"output": result}
                }
            })

        # Add tool results as a user turn
        contents.append({"role": "user", "parts": tool_response_parts})
        _set_status(f"Thinking… (tool round {round_num + 1}/{MAX_TOOL_ROUNDS})", 88, 166, 255)

    return None, f"Reached tool call limit ({MAX_TOOL_ROUNDS} rounds) without a final answer."

def _call_model(user_text):
    """Route the request to the appropriate model based on provider selection."""
    if _state["provider"] == 0:  # Gemini
        return _call_gemini(user_text)
    else:  # DeepSeek
        return _call_deepseek(user_text)

# -- UI helpers ----------------------------------------------------------------

BUBBLE_SPACING = 8.0
CHAT_P         = 8.0
BUBBLE_PAD     = 10.0
ROLE_H         = 16.0
ROLE_FONT      = 11
TEXT_FONT      = 13

def _measure_label_height(text, font_size, width):
    """Estimate the height a UILabel needs for wrapped text."""
    avg_char_w    = font_size * 0.55
    chars_per_line = max(1, int(width / avg_char_w))
    lines = 0
    for para in text.split("\n"):
        lines += 1 if para == "" else max(1, -(-len(para) // chars_per_line))
    return lines * (font_size * 1.35)

def _add_bubble(sv, turn, y, W):
    """Create one bubble view, add it to sv, return the bubble height."""
    is_user   = turn["role"] == "user"
    prefix    = "You" if is_user else ("Gemini" if _state["provider"] == 0 else "DeepSeek")
    tr,tg,tb  = (180,210,255) if is_user else (160,210,170)
    br,bg_,bb = (24,48,108)   if is_user else (15,38,22)
    text      = turn["text"]

    bubble_w = W - CHAT_P * 2
    text_w   = bubble_w - 20
    text_h   = _measure_label_height(text, TEXT_FONT, text_w)
    bubble_h = BUBBLE_PAD + ROLE_H + 4 + text_h + BUBBLE_PAD

    row_bg = new_view(CHAT_P, y, bubble_w, bubble_h, br, bg_, bb)
    corner(row_bg, 12)
    _none_vp(sv, "addSubview:", row_bg)

    lbl_role = new_label(10, BUBBLE_PAD, text_w, ROLE_H, ROLE_FONT, True)
    set_text(lbl_role, prefix, tr, tg, tb)
    _none_vp(row_bg, "addSubview:", lbl_role)

    lbl_text = new_label(10, BUBBLE_PAD + ROLE_H + 4, text_w, text_h, TEXT_FONT)
    set_text(lbl_text, text, 200, 210, 220)
    _none_vp(row_bg, "addSubview:", lbl_text)

    return row_bg, bubble_h

def _clear_bubbles():
    """Remove all bubble views (called on history clear)."""
    def _do():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        for v in _ui.get("bubble_views", []):
            _none_vp(v, "removeFromSuperview")
        _ui["bubble_views"] = []
        _ui["chat_next_y"]  = CHAT_P
        sv   = _ui["chat_scroll"]
        sv_h = _ui["chat_scroll_h"]
        sv_set_content_size(sv, _ui["chat_W"], sv_h)
        _ui["chat_content_h"] = sv_h
        _vp(pool, "drain")
    dispatch_main(_do)

def _update_chat_labels(history):
    """Append only the turns not yet rendered; never recreates existing bubbles."""
    already = len(_ui.get("bubble_views", []))
    new_turns = history[already:]   # only the turns we haven't drawn yet
    if not new_turns:
        return

    # Snapshot values needed inside the closure (avoid closure-over-mutable-dict races)
    turns_snapshot = list(new_turns)

    def _do():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        sv   = _ui["chat_scroll"]
        sv_h = _ui["chat_scroll_h"]
        W    = _ui["chat_W"]
        y    = _ui.get("chat_next_y", CHAT_P)

        for turn in turns_snapshot:
            row_bg, bubble_h = _add_bubble(sv, turn, y, W)
            _ui["bubble_views"].append(row_bg)
            y += bubble_h + BUBBLE_SPACING

        _ui["chat_next_y"] = y
        content_h = max(y + CHAT_P, sv_h)
        _ui["chat_content_h"] = content_h
        sv_set_content_size(sv, W, content_h)
        sv_scroll_to_bottom(sv, content_h, sv_h)
        _vp(pool, "drain")
    dispatch_main(_do)

def _set_status(text, r=139,g=148,b=158):
    def _do():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        set_text(_ui["lbl_status"], text, r,g,b, align=1)
        _vp(pool,"drain")
    dispatch_main(_do)

def _refresh_model_btn():
    if _state["provider"] == 0:
        name = GEMINI_MODELS[_state["model_index"]][1]
    else:
        name = DEEPSEEK_MODELS[_state["model_index"]][1]
    def _do():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        set_text(_ui["lbl_model"], f"{name} ▾", 170,190,220, align=1)
        _vp(pool,"drain")
    dispatch_main(_do)

def _refresh_provider_btn():
    name = PROVIDERS[_state["provider"]]
    def _do():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        set_text(_ui["lbl_provider"], f"{name} ▾", 170,190,220, align=1)
        _vp(pool,"drain")
    dispatch_main(_do)

# -- Send thread ---------------------------------------------------------------

def _do_send(user_text):
    _state["busy"] = True
    # Show the user message in UI immediately (optimistic)
    preview = list(_state["history"]) + [{"role": "user", "text": user_text}]
    _update_chat_labels(preview)
    _set_status("Thinking...", 88,166,255)

    reply, err = _call_model(user_text)
    if err:
        # Remove the optimistic bubble and revert
        def _revert():
            pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
            bubbles = _ui.get("bubble_views", [])
            if bubbles:
                _none_vp(bubbles[-1], "removeFromSuperview")
                bubbles.pop()
                # recalc next_y from scratch
                y = CHAT_P
                for v in bubbles:
                    fr = _get_rect(v, "frame")
                    y = fr.y + fr.h + BUBBLE_SPACING
                _ui["chat_next_y"] = y if bubbles else CHAT_P
            _vp(pool, "drain")
        dispatch_main(_revert)
        _set_status(f"Error: {err[:80]}", 248,81,73)
    else:
        # Commit both turns to history only on success
        _state["history"].append({"role": "user",  "text": user_text})
        _state["history"].append({"role": "model", "text": reply})
        _update_chat_labels(list(_state["history"]))
        _set_status("Ready", 139,148,158)

    _state["busy"] = False

# -- ObjC handler class --------------------------------------------------------

IMP = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)

def _on_send(self, sel):
    if _state["busy"]:
        return
    tf = _ui.get("tf_msg")
    if not tf:
        return
    text = ns_get_string(_vp(tf, "text"))
    if not text:
        return
    if not _state["api_key"]:
        _set_status("Set your API key first", 248,81,73)
        return
    def _clear():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        _none_vp(tf, "setText:", nsstr(""))
        _vp(tf, "resignFirstResponder")
        _vp(pool,"drain")
    dispatch_main(_clear)
    threading.Thread(target=_do_send, args=(text,), daemon=True).start()

def _on_provider(self, sel):
    def _show_picker():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        alert = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long
        )(_msgsend)(
            _cls("UIAlertController"),
            _sel("alertControllerWithTitle:message:preferredStyle:"),
            nsstr("Select Provider"), nsstr("Choose the API provider to use"), 1
        )
        for idx, provider in enumerate(PROVIDERS):
            mark = "✓  " if idx == _state["provider"] else "    "
            # Create a custom action that captures the index
            action = ctypes.CFUNCTYPE(
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p
            )(_msgsend)(
                _cls("UIAlertAction"),
                _sel("actionWithTitle:style:handler:"),
                nsstr(f"{mark}{provider}"), 0, None
            )
            # Store the index to use in the handler
            _none_vp(alert, "addAction:", action)
        
        cancel = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p
        )(_msgsend)(
            _cls("UIAlertAction"),
            _sel("actionWithTitle:style:handler:"),
            nsstr("Cancel"), 2, None
        )
        _none_vp(alert, "addAction:", cancel)
        vc = _ui.get("vc")
        if vc:
            _vp_vp_bool_vp(vc, "presentViewController:animated:completion:", alert, True, None)
        _vp(pool,"drain")
    dispatch_main(_show_picker)

def _on_model(self, sel):
    def _show_picker():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        alert = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long
        )(_msgsend)(
            _cls("UIAlertController"),
            _sel("alertControllerWithTitle:message:preferredStyle:"),
            nsstr("Select Model"), nsstr("Choose the model to use"), 1
        )
        
        if _state["provider"] == 0:
            models = GEMINI_MODELS
        else:
            models = DEEPSEEK_MODELS
            
        for idx, (model_id, model_name) in enumerate(models):
            mark = "✓  " if idx == _state["model_index"] else "    "
            action = ctypes.CFUNCTYPE(
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p
            )(_msgsend)(
                _cls("UIAlertAction"),
                _sel("actionWithTitle:style:handler:"),
                nsstr(f"{mark}{model_name}"), 0, None
            )
            # Store the index in a closure
            _none_vp(alert, "addAction:", action)
        
        cancel = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p
        )(_msgsend)(
            _cls("UIAlertAction"),
            _sel("actionWithTitle:style:handler:"),
            nsstr("Cancel"), 2, None
        )
        _none_vp(alert, "addAction:", cancel)
        vc = _ui.get("vc")
        if vc:
            _vp_vp_bool_vp(vc, "presentViewController:animated:completion:", alert, True, None)
        _vp(pool,"drain")
    dispatch_main(_show_picker)

def _on_clear(self, sel):
    _state["history"].clear()
    _clear_bubbles()
    _set_status("History cleared", 139,148,158)

def _on_save_key(self, sel):
    tf  = _ui.get("tf_key")
    key = ns_get_string(_vp(tf, "text")) if tf else ""
    if key:
        _state["api_key"] = key
        short = f"...{key[-4:]}" if len(key) > 4 else key
        def _upd(s=short):
            pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
            tf2 = _ui.get("tf_key")
            if tf2:
                _vp(tf2, "resignFirstResponder")
                _none_vp(tf2, "setText:", nsstr(""))
                _none_vp(tf2, "setPlaceholder:", nsstr(f"Key set ({s}) — tap to change"))
            _vp(pool,"drain")
        dispatch_main(_upd)
        _set_status("API key saved — start chatting!", 63,185,80)
    else:
        _set_status("Tap the key field and enter your API key", 248,81,73)

_imp_send      = IMP(_on_send)
_imp_provider  = IMP(_on_provider)
_imp_model     = IMP(_on_model)
_imp_clear     = IMP(_on_clear)
_imp_save_key  = IMP(_on_save_key)

NSObject    = _cls("NSObject")
_objc.objc_allocateClassPair.restype  = ctypes.c_void_p
_objc.objc_allocateClassPair.argtypes = [ctypes.c_void_p,ctypes.c_char_p,ctypes.c_size_t]
_GemHandler = _objc.objc_allocateClassPair(NSObject,b"GemHandler",0)

_objc.class_addMethod.restype  = ctypes.c_bool
_objc.class_addMethod.argtypes = [ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_char_p]
_objc.class_addMethod(_GemHandler,_sel("sendTapped"),      ctypes.cast(_imp_send,     ctypes.c_void_p),b"v@:")
_objc.class_addMethod(_GemHandler,_sel("providerTapped"),  ctypes.cast(_imp_provider, ctypes.c_void_p),b"v@:")
_objc.class_addMethod(_GemHandler,_sel("modelTapped"),     ctypes.cast(_imp_model,    ctypes.c_void_p),b"v@:")
_objc.class_addMethod(_GemHandler,_sel("clearTapped"),     ctypes.cast(_imp_clear,    ctypes.c_void_p),b"v@:")
_objc.class_addMethod(_GemHandler,_sel("saveKeyTapped"),   ctypes.cast(_imp_save_key, ctypes.c_void_p),b"v@:")

_objc.objc_registerClassPair.restype  = None
_objc.objc_registerClassPair.argtypes = [ctypes.c_void_p]
_objc.objc_registerClassPair(_GemHandler)

_handler = _vp(_vp(_GemHandler,"alloc"),"init")

_f_add = ctypes.CFUNCTYPE(None,ctypes.c_void_p,ctypes.c_void_p,
                           ctypes.c_void_p,ctypes.c_void_p,ctypes.c_ulong)(_msgsend)

# -- Build and present ---------------------------------------------------------

def build_and_present():
    app    = _vp(_cls("UIApplication"),"sharedApplication")
    window = _vp(app,"keyWindow")
    rootVC = _vp(window,"rootViewController")

    # Read REAL window dimensions at runtime
    win_frame = _get_rect(window, "frame")
    W = win_frame.w if win_frame.w > 100 else 390.0
    H = win_frame.h if win_frame.h > 200 else 750.0
    print(f"{YELLOW}Window: {W} x {H}{RESET}")

    P       = 14.0
    HDR_H   = 86.0
    PROVIDER_H = 36.0  # New row for provider selector
    KEY_H   = 44.0
    INPUT_H = 50.0
    DIV     = 1.0
    GAP     = 5.0

    # Account for safe area bottom inset (home indicator on notched/Dynamic Island devices)
    safe_insets = _vp(window, "safeAreaInsets") if hasattr(_vp, '__call__') else None
    try:
        class UIEdgeInsets(ctypes.Structure):
            _fields_ = [("top", ctypes.c_double), ("left", ctypes.c_double),
                        ("bottom", ctypes.c_double), ("right", ctypes.c_double)]
        _get_insets = ctypes.CFUNCTYPE(UIEdgeInsets, ctypes.c_void_p, ctypes.c_void_p)(_msgsend)
        insets = _get_insets(window, _sel("safeAreaInsets"))
        SAFE_BOTTOM = max(0.0, insets.bottom)
    except Exception:
        SAFE_BOTTOM = 34.0  # safe fallback for devices with home indicator

    # Fixed top: header + divider + gap + provider row + gap + key row + gap
    TOP_H = HDR_H + DIV + GAP + PROVIDER_H + GAP + KEY_H + GAP
    # Fixed bottom: divider + gap + input bar + safe area bottom padding
    BOT_H = DIV + GAP + INPUT_H + 8.0 + SAFE_BOTTOM
    # Chat area gets everything in between
    CHAT_H = max(80.0, H - TOP_H - BOT_H)

    newVC     = _vp(_vp(_cls("UIViewController"),"alloc"),"init")
    root_view = _vp(newVC,"view")
    _ui["vc"] = newVC

    _none_vp(root_view,"setBackgroundColor:",color(13,17,23))
    _vp_rect(root_view,"setFrame:",0,0,W,H)

    # -- Main scroll view (full screen, scrollable so keyboard doesn't cover input) --
    KEYBOARD_PAD = 320.0   # extra empty space at bottom — scroll down to clear keyboard
    main_scroll = new_scrollview(0, 0, W, H)
    _none_vp(root_view,"addSubview:",main_scroll)
    _ui["main_scroll"] = main_scroll

    # Total scrollable content height: natural layout + keyboard pad
    y_input_natural = TOP_H + CHAT_H + DIV + GAP   # where input bar sits in the content
    CONTENT_H = y_input_natural + INPUT_H + 8.0 + SAFE_BOTTOM + KEYBOARD_PAD
    sv_set_content_size(main_scroll, W, CONTENT_H)

    # Helper: add subview to main_scroll instead of root_view
    def add(view): _none_vp(main_scroll, "addSubview:", view)

    # -- Header ----------------------------------------------------------------
    hdr = new_view(0,0,W,HDR_H, 18,22,30)
    add(hdr)

    lbl_title = new_label(P,36,180,26, 18,True)
    _none_vp(hdr,"addSubview:",lbl_title)

    lbl_status = new_label(P,66,W-P*2,16, 10)
    _none_vp(hdr,"addSubview:",lbl_status)
    _ui["lbl_status"] = lbl_status

    model_btn = _vp_rect(_vp(_cls("UIButton"),"alloc"),"initWithFrame:",W-152,34,140,30)
    _none_vp(model_btn,"setBackgroundColor:",color(28,34,48))
    corner(model_btn,8)
    _f_add(model_btn,_sel("addTarget:action:forControlEvents:"),_handler,_sel("modelTapped"),64)
    lbl_model = new_label(4,0,132,30, 11)
    _none_vp(model_btn,"addSubview:",lbl_model)
    _none_vp(hdr,"addSubview:",model_btn)
    _ui["lbl_model"] = lbl_model

    y = HDR_H + DIV
    add(new_view(0,HDR_H,W,DIV, 33,38,45))
    y += GAP

    # -- Provider selector row ------------------------------------------------
    provider_btn = _vp_rect(_vp(_cls("UIButton"),"alloc"),"initWithFrame:",P,y,W-P*2,PROVIDER_H)
    _none_vp(provider_btn,"setBackgroundColor:",color(28,34,48))
    corner(provider_btn,8)
    _f_add(provider_btn,_sel("addTarget:action:forControlEvents:"),_handler,_sel("providerTapped"),64)
    lbl_provider = new_label(0,0,W-P*2,PROVIDER_H, 13,True)
    _none_vp(provider_btn,"addSubview:",lbl_provider)
    add(provider_btn)
    _ui["lbl_provider"] = lbl_provider
    _ui["provider_btn"] = provider_btn

    y += PROVIDER_H + GAP

    # -- API key row -----------------------------------------------------------
    key_w = W - P*2 - 76.0
    key_bg = new_view(P,y,key_w,KEY_H, 22,27,34)
    corner(key_bg,10)
    add(key_bg)
    tf_key = new_textfield(0,0,key_w,KEY_H,"Enter API key...",12,True)
    _none_vp(key_bg,"addSubview:",tf_key)
    _ui["tf_key"] = tf_key

    save_btn = _vp_rect(_vp(_cls("UIButton"),"alloc"),"initWithFrame:",P+key_w+GAP,y,68,KEY_H)
    _none_vp(save_btn,"setBackgroundColor:",color(35,134,54))
    corner(save_btn,10)
    _f_add(save_btn,_sel("addTarget:action:forControlEvents:"),_handler,_sel("saveKeyTapped"),64)
    lbl_save = new_label(0,0,68,KEY_H, 12,True)
    _none_vp(save_btn,"addSubview:",lbl_save)
    add(save_btn)

    y += KEY_H + GAP
    add(new_view(0,y,W,DIV, 33,38,45))
    y += DIV + GAP

    # -- Chat scroll view (fills remaining space above input bar) --------------
    chat_scroll = new_scrollview(0, y, W, CHAT_H)
    add(chat_scroll)
    sv_set_content_size(chat_scroll, W, CHAT_H)
    _ui["chat_scroll"]    = chat_scroll
    _ui["chat_scroll_h"]  = CHAT_H
    _ui["chat_content_h"] = CHAT_H
    _ui["chat_W"]         = W
    _ui["bubble_views"]   = []
    _ui["chat_next_y"]    = CHAT_P

    # -- Input bar — placed in scroll content just below chat area -------------
    y_input = y_input_natural
    add(new_view(0,y_input-GAP,W,DIV, 33,38,45))

    SEND_W = 52.0
    CLR_W  = 38.0
    tf_w   = W - P*2 - SEND_W - CLR_W - GAP*2

    msg_bg = new_view(P,y_input,tf_w,INPUT_H, 22,27,34)
    corner(msg_bg,12)
    add(msg_bg)
    tf_msg = new_textfield(0,0,tf_w,INPUT_H,"Type a message...",13)
    _none_vp(msg_bg,"addSubview:",tf_msg)
    _ui["tf_msg"] = tf_msg

    send_x   = P + tf_w + GAP
    send_btn = _vp_rect(_vp(_cls("UIButton"),"alloc"),"initWithFrame:",send_x,y_input,SEND_W,INPUT_H)
    _none_vp(send_btn,"setBackgroundColor:",color(35,134,54))
    corner(send_btn,12)
    _f_add(send_btn,_sel("addTarget:action:forControlEvents:"),_handler,_sel("sendTapped"),64)
    lbl_send = new_label(0,0,SEND_W,INPUT_H, 20,True)
    _none_vp(send_btn,"addSubview:",lbl_send)
    add(send_btn)

    clr_x    = send_x + SEND_W + GAP
    clear_btn = _vp_rect(_vp(_cls("UIButton"),"alloc"),"initWithFrame:",clr_x,y_input,CLR_W,INPUT_H)
    _none_vp(clear_btn,"setBackgroundColor:",color(68,30,30))
    corner(clear_btn,12)
    _f_add(clear_btn,_sel("addTarget:action:forControlEvents:"),_handler,_sel("clearTapped"),64)
    lbl_clr = new_label(0,0,CLR_W,INPUT_H, 13,True)
    _none_vp(clear_btn,"addSubview:",lbl_clr)
    add(clear_btn)

    # -- Present ---------------------------------------------------------------
    vc_refs = (ctypes.c_void_p * 2)(rootVC, newVC)

    def present(ctx):
        arr = ctypes.cast(ctx, ctypes.POINTER(ctypes.c_void_p))
        _vp_vp_bool_vp(arr[0],"presentViewController:animated:completion:",arr[1],True,None)
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        set_text(lbl_title,  "AI Chat (Gemini/DeepSeek)",  88,166,255)
        set_text(lbl_status, "Select provider and enter API key", 139,148,158, align=1)
        set_text(lbl_model,  f"{GEMINI_MODELS[0][1]} ▾",   170,190,220, align=1)
        set_text(lbl_provider, f"{PROVIDERS[0]} ▾",        170,190,220, align=1)
        set_text(lbl_save,   "Set Key",                    255,255,255, align=1)
        set_text(lbl_send,   "▶",                          255,255,255, align=1)
        set_text(lbl_clr,    "✕",                          248,81,73,   align=1)
        _vp(pool,"drain")
        print(f"{GREEN}AI Chat ready! (W={W:.0f} H={H:.0f} chat_h={CHAT_H:.0f}){RESET}")

    cb = _DISPATCH_FN(present)
    _dispatch_callbacks.append(cb)
    _libdispatch.dispatch_async_f(
        ctypes.c_void_p(_main_q_addr),
        ctypes.cast(vc_refs,ctypes.c_void_p),
        ctypes.cast(cb,ctypes.c_void_p))

# -- Main ----------------------------------------------------------------------

def main():
    print(f"{YELLOW}Starting AI Chat (Gemini + DeepSeek)...{RESET}")
    build_and_present()
    print(f"{YELLOW}UI launched.{RESET}")
    while True:
        time.sleep(60)

if __name__ == "__main__":
    main()