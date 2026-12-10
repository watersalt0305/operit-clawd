#!/usr/bin/env python3
"""把 clawd_pet/sprites/ 里的序列帧内联进 clawd_pet/main.js（base64 data URI）。

为什么需要：`buildSpr()` 通过 `Tools.Files.list()` 判断素材是否可读，而 `pet.html`
只能加载 `sprites/<name>.png` 这样的相对路径。当沙盒的文件执行器不可用
（例：Shizuku 未运行）时，list 抛异常被吞 → `SPR` 为空 → 画布永远拿不到 `.on`，
悬浮窗在屏上却完全空白，而 `clawd_status` 仍然显示一切正常。

内联之后素材不再依赖文件系统。降级式改动：目录能列出时仍然走原来的相对路径，
用户自己放进 `CFG_DIR/sprites` 的素材照旧优先；只有列表失败时才用内联数据。

用法:
    python3 tools/inline-sprites.py            # 重新生成 base64 并打补丁
    python3 tools/inline-sprites.py --check    # 只校验 main.js 是否与 sprites/ 同步
"""
import base64
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'clawd_pet')
MAIN_JS = os.path.join(PKG, 'main.js')
SPR_DIR = os.path.join(PKG, 'sprites')

DECL = 'const SPR_DATA = '
FN_ANCHOR = 'async function buildSpr()'

LIST_OLD = ("  let names = {};\n"
            "  try { const r = await Tools.Files.list(dir); ((r && r.entries) || []).forEach("
            "function (e) { names[e.name] = 1; }); } catch (e) { }\n")
LIST_NEW = ("  let names = {}, fsOk = false;\n"
            "  try { const r = await Tools.Files.list(dir); ((r && r.entries) || []).forEach("
            "function (e) { names[e.name] = 1; }); fsOk = true; } catch (e) { }\n"
            "  if (!fsOk || !Object.keys(names).length) {   // 文件工具不可用：退回内联素材\n"
            "    for (const k in SPR_DATA) names[k + '.png'] = 1;\n"
            "  }\n")

SRC_OLD = "src: 'sprites/' + f + '.png?v=' + v"
SRC_NEW = "src: (!fsOk && SPR_DATA[f]) ? SPR_DATA[f] : ('sprites/' + f + '.png?v=' + v)"


def sprite_data():
    data = {}
    for fn in sorted(os.listdir(SPR_DIR)):
        if fn.endswith('.png'):
            with open(os.path.join(SPR_DIR, fn), 'rb') as f:
                raw = f.read()
            data[fn[:-4]] = 'data:image/png;base64,' + base64.b64encode(raw).decode()
    return data


def strip_decl(src):
    """去掉已有的 SPR_DATA 声明，便于重新生成。"""
    i = src.find(DECL)
    if i < 0:
        return src
    j = src.find('\n', i)
    return src[:i] + src[j + 1:]


def build(src, data):
    body = strip_decl(src)

    if FN_ANCHOR not in body:
        raise SystemExit('ERROR: anchor "%s" not found' % FN_ANCHOR)

    if LIST_OLD in body:
        body = body.replace(LIST_OLD, LIST_NEW, 1)
    elif LIST_NEW not in body:
        raise SystemExit('ERROR: Tools.Files.list anchor not found')

    if SRC_OLD in body:
        body = body.replace(SRC_OLD, SRC_NEW)
    elif SRC_NEW not in body:
        raise SystemExit('ERROR: src anchor not found')

    return body.replace(
        FN_ANCHOR,
        '%s%s;\n%s' % (DECL, json.dumps(data, sort_keys=True, separators=(',', ':')), FN_ANCHOR),
        1,
    )


def main():
    check = '--check' in sys.argv[1:]

    with open(MAIN_JS, encoding='utf-8') as f:
        src = f.read()

    data = sprite_data()
    patched = build(src, data)

    if check:
        if patched != src:
            print('main.js 与 sprites/ 不同步，请运行: python3 tools/inline-sprites.py')
            return 1
        print('ok: %d sprites inlined, in sync' % len(data))
        return 0

    if patched == src:
        print('already up to date (%d sprites)' % len(data))
        return 0

    with open(MAIN_JS, 'w', encoding='utf-8') as f:
        f.write(patched)
    print('inlined %d sprites -> clawd_pet/main.js (%d bytes)'
          % (len(data), len(patched.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
