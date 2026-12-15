# 粘贴哨兵 / Paste Sentinel

> 粘贴之前，先看一眼。

一个 Windows 本地小工具：复制内容后，在发给 AI、同事或贴到网页之前，检查里面有没有密码、API Key、手机号、内网地址等敏感信息，并允许一键替换为 `[已隐藏:xxx]`。

**全程本机运行：不联网、不注册、不上传。**

![弹窗截图](screenshots/dialog.png)

## 功能

- **内置规则**：32 条通用规则（默认启用 31 条），覆盖常见凭证、个人信息、内网地址
- **场景规则包**：开发 / 学术 / 职场，按需开启
- **自定义规则、白名单、规则搜索、导入/导出**
- **检查弹窗**：打码显示、行号、严重程度；可选择「全部替换后再复制 / 仍然复制原文 / 取消」
- **这次跳过、不再提醒这类**
- 全局热键（默认 `Ctrl+Alt+Q`，可改）、复制后自动检查（默认开启）
- 悬浮球常驻、开机自启
- **检查历史**：只记录时间、命中类型、处理方式，不保存原文
- **便携版**：自带 Python 运行环境，免安装

![官网首屏](screenshots/site.png)

## 下载

- 官网：<https://sentinel.echocomment.work>
- 也可在本仓库的 Releases 下载便携版 zip（约 21 MB）

支持 Windows 10 / 11（64 位）。解压后运行 `静默启动.vbs` 或 `启动.bat`。

> 如果 Windows 弹出「智能应用控制已阻止此应用」：右键下载的 zip → 属性 → 勾选「解除锁定」→ 确定 → **完整解压**后再运行，不要直接在压缩包里双击文件。

## 使用

1. 复制内容（Ctrl+C）
2. 按 `Ctrl+Alt+Q`，或点右下角的小球
3. 在弹窗里选择：全部替换后再复制 / 仍然复制原文 / 取消

也可以开启「复制后自动检查」，之后每次复制都会自动检查。

## 从源码运行

要求：Windows 10/11、Python 3.10+（开发和测试在 3.12）。

```bash
pip install -r requirements.txt
python main.py
```

可选：把 `config.example.json` 复制为 `config.json` 再改（快捷键、白名单等）。`config.json`、`state.json`、`history.json` 已在 `.gitignore` 里，不会提交。

自测：

```bash
python main.py --test
python main.py --flowtest
```

说明：

- `keyboard` 用于注册全局热键；如果热键无效，可以试试以管理员身份运行，或直接点悬浮球
- `pyperclip` 用于读写剪贴板
- `Pillow` 用于把悬浮球画得更平滑；没有 Pillow 时会退回 Tk 绘制（边缘会有点锯齿）

## 规则怎么写

规则就是项目根目录的 `rules.json`，本地 JSON，可以直接打开修改。一条规则：

```json
{
  "id": "openai_key",
  "name": "API Key",
  "category": "凭证",
  "kind": "regex",
  "pattern": "(?i)(?<![A-Za-z0-9_])sk-[A-Za-z0-9_\\-]{16,}",
  "severity": "high",
  "replacement": "[已隐藏:API Key]",
  "note": "形如 sk- 开头的一长串，常见于各类大模型 API Key",
  "pack": "base"
}
```

- `kind`：`regex`（正则）或 `keyword`（关键词，会转义）
- `enabled`：开关；在设置里也可以勾选
- `pack`：`base` 通用 / `dev` 开发 / `academic` 学术 / `office` 职场
- 多处命中重叠时：严重级别优先，其次命中内容更长；贪心去重

也可以在程序的「设置」里加自定义规则、加白名单、导入/导出规则。

## 项目结构

| 文件 | 作用 |
|---|---|
| `main.py` | 启动流程、剪贴板轮询、全局热键、单实例、托盘 |
| `engine.py` | 规则加载、扫描、去重、打码、替换 |
| `ui.py` | 界面：结果弹窗、悬浮球、菜单、提示 |
| `settings_ui.py` | 设置窗口、自定义规则 |
| `history.py` / `history_ui.py` | 检查历史（只存类型） |
| `theme.py` | 颜色和字体 |
| `tray.py` | Windows 托盘图标（原生 API；被策略禁止时自动跳过） |
| `rules.json` | 规则文件 |

## 隐私

- 检测全部在本机完成，程序不发起任何网络请求
- 不注册、不登录、没有云端
- 检查历史只存「时间 / 命中类型 / 处理方式」，不保存剪贴板原文
- 规则是本地 JSON，可查看、可修改、可删除

## 已知限制

- 基于正则规则：**会误报，也会漏报**；不能替代专业 DLP 方案
- 目前仅支持 Windows 10/11 64 位、仅文本检测
- 单次扫描有字符上限（默认 20 万字符）
- 悬浮球/弹窗不置顶，避免遮挡其他程序

## 许可证

MIT，见 [LICENSE](LICENSE)。
