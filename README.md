# 力工推文工作台

[下载 Windows x64 桌面版](https://github.com/BenChenEternity/jygw-post/releases/latest/download/JygwStudio-Windows-x64.exe) · [版本说明](https://github.com/BenChenEternity/jygw-post/releases/latest)

为北京大学力学与工程科学学院就业工作委员会制作秀米图文。工作台沿用原有的栏目、材料区和右侧预览，提供「阅·力」「共振」「引航」「启程」「汇聚」「砺锋」和普通推文共十套版式。

## 使用

Windows 10 / 11 x64 电脑上，下载并双击 EXE。需要 Microsoft Edge WebView2、Edge 或 Chrome，以及已登录的 WorkBuddy 桌面版或 Codex。无需安装 Python、写稿技能、WorkBuddy CLI 或单独的排版助手。

1. 选择栏目和版式，检查固定前言，关闭本期不需要的模块。拖入 Word、PDF、PPTX、文本或图片，也可以粘贴材料。
2. 选择写稿工具，点击 **生成**。工作台整理材料、请求写稿并在本机排版。此时不会登录秀米或上传图片。
3. 使用 WorkBuddy 时，工作台自动复制本次指令并打开桌面版。请新建任务，按 **Ctrl+V** 粘贴，再按 **Enter** 发送一次。需要修改时，在刚才的会话里直接提出要求，例如“把嘉宾经历拆成两段，把最后一段压到 80 字”。等右侧预览版本更新，再核对正文、照片、报名二维码和署名。
4. 点击 **发布到秀米**。首次使用或登录过期时，在秀米官方窗口登录。工作台仅创建一份可编辑的秀米草稿，不向公众号群发，不覆盖原稿。若检测到新回稿，会先刷新预览，需再次点击发布。

保存后会从秀米回读同一稿件的标题、摘要、正文、配图和封面，核对通过后才显示成功。若返回的稿件为空或内容不符，工作台会保留本机预览。此时「重新核对原稿」只检查已有编号，不会再次上传或创建草稿。

修改材料、切换模块或重新生成会替换对应版式的预览。保持工作台打开直到完成，退出会清除本机临时稿和回稿通道。已经存入秀米的稿件可从「我的秀米」打开。

## 写稿工具

**WorkBuddy** 使用剪贴板交接。点击生成会替换剪贴板当前内容，只复制本次任务的本机路径和写稿指令。工作台不读取 WorkBuddy 对话，不模拟键盘或鼠标。若中途复制了其他内容，点击「重新复制并打开 WorkBuddy」可取回同一条指令。已经发送的任务请等待回稿，无需反复发送。如果 WorkBuddy 请求文件权限，请核对任务后决定是否允许。

**Codex** 直接调用本机已登录的 [Codex 命令行工具](https://learn.chatgpt.com/docs/non-interactive-mode)，通过标准输入传递文稿和要求，使用图片联系表选图，并按指定格式获取结果。当前以临时会话运行，不保留可在桌面续写的会话。

## 文案和隐私

- [固定文案与署名](config/fixed-text.json) 和 [写稿规则](config/writing-rules.md) 由 GitHub 公开维护。只放适合公开的内容。网络不可用时使用缓存或内置版本。每次生成会固定本稿所用的配置。
- 选中的写稿工具会处理本期材料、文件名和图片联系表。模型服务按照该工具的账号与设置使用额度。工作台不将用户稿件上传 GitHub。
- WorkBuddy 通过当前 Windows 用户目录下的 `%LOCALAPPDATA%\JygwDrafts\<任务码>` 交换材料和回稿。发布成功、放弃或正常退出后清理工作台创建的临时文件。写稿工具自身的会话记录由用户管理。
- 秀米登录状态通过 Windows 数据保护服务加密保存在当前用户下。共用电脑请在「使用说明」中清除本机登录。

## 从源码构建

在 Windows x64 上使用 Python 3.13、.NET Framework 4.8 和系统自带的 C# 编译器。在仓库根目录运行以下命令。

```powershell
python -m pip install -r desktop/requirements.txt
python desktop/build.py
```

输出为 `dist/力工推文工作台.exe`。桌面窗口、剪贴板交接和构建入口位于 `desktop/`，界面位于 `frontend/`，材料解析和模板组合位于 `studio/`，秀米草稿由 `xiumi_writer/` 负责。原网页地址只引导下载。
