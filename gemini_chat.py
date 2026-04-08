#!/usr/bin/env python3
# gemini_chat.py  -  Gemini chat UI for a-Shell (iOS)
# Usage: python3 ~/Documents/gemini_chat.py

import sys, os, json, threading, time, urllib.request, urllib.error
import ctypes, ctypes.util

GREEN  = "\033[92m"; YELLOW = "\033[93m"; RED = "\033[91m"
BOLD   = "\033[1m";  RESET  = "\033[0m"

MODELS = [
    ("gemini-2.0-flash",      "2.0 Flash"),
    ("gemini-2.0-flash-lite", "2.0 Flash Lite"),
    ("gemini-1.5-pro",        "1.5 Pro"),
    ("gemini-1.5-flash",      "1.5 Flash"),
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
    "model_index": 0,
    "history":     [],
    "busy":        False,
}
_ui = {}

# -- Gemini API ----------------------------------------------------------------

def _call_gemini(user_text):
    model_id = MODELS[_state["model_index"]][0]
    api_key  = _state["api_key"].strip()
    if not api_key:
        return None, "No API key set"

    contents = []
    for turn in _state["history"]:
        contents.append({"role": turn["role"], "parts": [{"text": turn["text"]}]})
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    url     = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{model_id}:generateContent?key={api_key}")
    payload = json.dumps({"contents": contents}).encode()
    req     = urllib.request.Request(url, data=payload,
                  headers={"Content-Type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        reply = data["candidates"][0]["content"]["parts"][0]["text"]
        return reply, None
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:    msg = json.loads(body)["error"]["message"]
        except: msg = body[:120]
        return None, msg
    except Exception as e:
        return None, str(e)

# -- UI helpers ----------------------------------------------------------------

def _update_chat_labels(history):
    def _do():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        n      = _ui["max_labels"]
        sv     = _ui["chat_scroll"]
        sv_h   = _ui["chat_scroll_h"]
        ch     = _ui["chat_content_h"]
        offset = max(0, len(history) - n)
        for i in range(n):
            lbl_role = _ui[f"lbl_role_{i}"]
            lbl_text = _ui[f"lbl_text_{i}"]
            row_bg   = _ui[f"row_bg_{i}"]
            idx = offset + i
            if idx < len(history):
                turn      = history[idx]
                is_user   = turn["role"] == "user"
                prefix    = "You" if is_user else "Gemini"
                tr,tg,tb  = (180,210,255) if is_user else (160,210,170)
                br,bg_,bb = (24,48,108)   if is_user else (15,38,22)
                set_text(lbl_role, prefix,             tr,tg,tb)
                set_text(lbl_text, turn["text"][:240], 200,210,220)
                _none_vp(row_bg,"setBackgroundColor:",color(br,bg_,bb))
            else:
                set_text(lbl_role, "", 13,17,23)
                set_text(lbl_text, "", 13,17,23)
                _none_vp(row_bg,"setBackgroundColor:",color(18,22,28))
        sv_scroll_to_bottom(sv, ch, sv_h)
        _vp(pool,"drain")
    dispatch_main(_do)

def _set_status(text, r=139,g=148,b=158):
    def _do():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        set_text(_ui["lbl_status"], text, r,g,b, align=1)
        _vp(pool,"drain")
    dispatch_main(_do)

def _refresh_model_btn():
    name = MODELS[_state["model_index"]][1]
    def _do():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        set_text(_ui["lbl_model"], f"{name} ▾", 170,190,220, align=1)
        _vp(pool,"drain")
    dispatch_main(_do)

# -- Send thread ---------------------------------------------------------------

def _do_send(user_text):
    _state["busy"] = True
    _state["history"].append({"role":"user","text":user_text})
    _update_chat_labels(list(_state["history"]))
    _set_status("Thinking...", 88,166,255)

    reply, err = _call_gemini(user_text)
    if err:
        _state["history"].pop()
        _update_chat_labels(list(_state["history"]))
        _set_status(f"Error: {err[:70]}", 248,81,73)
    else:
        _state["history"].append({"role":"model","text":reply})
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

def _on_model(self, sel):
    def _show_picker():
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        alert = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long
        )(_msgsend)(
            _cls("UIAlertController"),
            _sel("alertControllerWithTitle:message:preferredStyle:"),
            nsstr("Select Model"), nsstr("Choose the Gemini model to use"), 1
        )
        for idx, (model_id, model_name) in enumerate(MODELS):
            mark = "✓  " if idx == _state["model_index"] else "    "
            action = ctypes.CFUNCTYPE(
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p
            )(_msgsend)(
                _cls("UIAlertAction"),
                _sel("actionWithTitle:style:handler:"),
                nsstr(f"{mark}{model_name}"), 0, None
            )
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
    _update_chat_labels([])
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

_imp_send     = IMP(_on_send)
_imp_model    = IMP(_on_model)
_imp_clear    = IMP(_on_clear)
_imp_save_key = IMP(_on_save_key)

NSObject    = _cls("NSObject")
_objc.objc_allocateClassPair.restype  = ctypes.c_void_p
_objc.objc_allocateClassPair.argtypes = [ctypes.c_void_p,ctypes.c_char_p,ctypes.c_size_t]
_GemHandler = _objc.objc_allocateClassPair(NSObject,b"GemHandler",0)

_objc.class_addMethod.restype  = ctypes.c_bool
_objc.class_addMethod.argtypes = [ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_char_p]
_objc.class_addMethod(_GemHandler,_sel("sendTapped"),    ctypes.cast(_imp_send,    ctypes.c_void_p),b"v@:")
_objc.class_addMethod(_GemHandler,_sel("modelTapped"),   ctypes.cast(_imp_model,   ctypes.c_void_p),b"v@:")
_objc.class_addMethod(_GemHandler,_sel("clearTapped"),   ctypes.cast(_imp_clear,   ctypes.c_void_p),b"v@:")
_objc.class_addMethod(_GemHandler,_sel("saveKeyTapped"), ctypes.cast(_imp_save_key,ctypes.c_void_p),b"v@:")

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
    KEY_H   = 44.0
    INPUT_H = 50.0
    DIV     = 1.0
    GAP     = 5.0

    # Fixed top: header + divider + gap + key row + gap
    TOP_H = HDR_H + DIV + GAP + KEY_H + GAP
    # Fixed bottom: divider + gap + input bar + bottom padding
    BOT_H = DIV + GAP + INPUT_H + 8.0
    # Chat area gets everything in between
    CHAT_H = max(80.0, H - TOP_H - BOT_H)

    newVC     = _vp(_vp(_cls("UIViewController"),"alloc"),"init")
    root_view = _vp(newVC,"view")
    _ui["vc"] = newVC

    _none_vp(root_view,"setBackgroundColor:",color(13,17,23))
    _vp_rect(root_view,"setFrame:",0,0,W,H)

    # -- Header ----------------------------------------------------------------
    hdr = new_view(0,0,W,HDR_H, 18,22,30)
    _none_vp(root_view,"addSubview:",hdr)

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
    _none_vp(root_view,"addSubview:",new_view(0,HDR_H,W,DIV, 33,38,45))
    y += GAP

    # -- API key row -----------------------------------------------------------
    key_w = W - P*2 - 76.0
    key_bg = new_view(P,y,key_w,KEY_H, 22,27,34)
    corner(key_bg,10)
    _none_vp(root_view,"addSubview:",key_bg)
    tf_key = new_textfield(0,0,key_w,KEY_H,"Enter API key...",12,True)
    _none_vp(key_bg,"addSubview:",tf_key)
    _ui["tf_key"] = tf_key

    save_btn = _vp_rect(_vp(_cls("UIButton"),"alloc"),"initWithFrame:",P+key_w+GAP,y,68,KEY_H)
    _none_vp(save_btn,"setBackgroundColor:",color(35,134,54))
    corner(save_btn,10)
    _f_add(save_btn,_sel("addTarget:action:forControlEvents:"),_handler,_sel("saveKeyTapped"),64)
    lbl_save = new_label(0,0,68,KEY_H, 12,True)
    _none_vp(save_btn,"addSubview:",lbl_save)
    _none_vp(root_view,"addSubview:",save_btn)

    y += KEY_H + GAP
    _none_vp(root_view,"addSubview:",new_view(0,y,W,DIV, 33,38,45))
    y += DIV + GAP

    # -- Chat scroll view (fills remaining space above input bar) --------------
    MAX_LABELS = 8
    MSG_H      = 58.0
    CHAT_P     = 5.0
    content_h  = CHAT_P + MAX_LABELS * (MSG_H + CHAT_P)

    chat_scroll = new_scrollview(0, y, W, CHAT_H)
    _none_vp(root_view,"addSubview:",chat_scroll)
    sv_set_content_size(chat_scroll, W, content_h)
    _ui["chat_scroll"]    = chat_scroll
    _ui["chat_scroll_h"]  = CHAT_H
    _ui["chat_content_h"] = content_h
    _ui["max_labels"]     = MAX_LABELS

    for i in range(MAX_LABELS):
        row_y  = CHAT_P + i*(MSG_H + CHAT_P)
        row_bg = new_view(CHAT_P,row_y,W-CHAT_P*2,MSG_H, 18,22,28)
        corner(row_bg,10)
        _none_vp(chat_scroll,"addSubview:",row_bg)
        _ui[f"row_bg_{i}"] = row_bg

        lbl_role = new_label(10,5,W-CHAT_P*2-20,16, 11,True)
        _none_vp(row_bg,"addSubview:",lbl_role)
        _ui[f"lbl_role_{i}"] = lbl_role

        lbl_text = new_label(10,23,W-CHAT_P*2-20,30, 12)
        _none_vp(row_bg,"addSubview:",lbl_text)
        _ui[f"lbl_text_{i}"] = lbl_text

    # -- Input bar — anchored from the bottom of the view ---------------------
    y_input = H - INPUT_H - 8.0
    _none_vp(root_view,"addSubview:",new_view(0,y_input-GAP,W,DIV, 33,38,45))

    SEND_W = 52.0
    CLR_W  = 38.0
    tf_w   = W - P*2 - SEND_W - CLR_W - GAP*2

    msg_bg = new_view(P,y_input,tf_w,INPUT_H, 22,27,34)
    corner(msg_bg,12)
    _none_vp(root_view,"addSubview:",msg_bg)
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
    _none_vp(root_view,"addSubview:",send_btn)

    clr_x    = send_x + SEND_W + GAP
    clear_btn = _vp_rect(_vp(_cls("UIButton"),"alloc"),"initWithFrame:",clr_x,y_input,CLR_W,INPUT_H)
    _none_vp(clear_btn,"setBackgroundColor:",color(68,30,30))
    corner(clear_btn,12)
    _f_add(clear_btn,_sel("addTarget:action:forControlEvents:"),_handler,_sel("clearTapped"),64)
    lbl_clr = new_label(0,0,CLR_W,INPUT_H, 13,True)
    _none_vp(clear_btn,"addSubview:",lbl_clr)
    _none_vp(root_view,"addSubview:",clear_btn)

    # -- Present ---------------------------------------------------------------
    vc_refs = (ctypes.c_void_p * 2)(rootVC, newVC)

    def present(ctx):
        arr = ctypes.cast(ctx, ctypes.POINTER(ctypes.c_void_p))
        _vp_vp_bool_vp(arr[0],"presentViewController:animated:completion:",arr[1],True,None)
        pool = _vp(_vp(_cls("NSAutoreleasePool"),"alloc"),"init")
        set_text(lbl_title,  "Gemini Chat",                  88,166,255)
        set_text(lbl_status, "Enter API key to get started", 139,148,158, align=1)
        set_text(lbl_model,  f"{MODELS[0][1]} ▾",            170,190,220, align=1)
        set_text(lbl_save,   "Set Key",                      255,255,255, align=1)
        set_text(lbl_send,   "▶",                            255,255,255, align=1)
        set_text(lbl_clr,    "✕",                            248,81,73,   align=1)
        _vp(pool,"drain")
        print(f"{GREEN}Gemini Chat ready! (W={W:.0f} H={H:.0f} chat_h={CHAT_H:.0f}){RESET}")

    cb = _DISPATCH_FN(present)
    _dispatch_callbacks.append(cb)
    _libdispatch.dispatch_async_f(
        ctypes.c_void_p(_main_q_addr),
        ctypes.cast(vc_refs,ctypes.c_void_p),
        ctypes.cast(cb,ctypes.c_void_p))

# -- Main ----------------------------------------------------------------------

def main():
    print(f"{YELLOW}Starting Gemini Chat...{RESET}")
    build_and_present()
    print(f"{YELLOW}UI launched.{RESET}")
    while True:
        time.sleep(60)

if __name__ == "__main__":
    main()
