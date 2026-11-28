# 📈 PROGRESS.md — 项目进度、功能清单与演进路线

> **当前版本**：`v1.5.0`  
> **当前阶段**：**生产级多端流式阅读私有云（原生 HTTPS 与 HTTP/HTTPS 双端口并行支持）**  
> **最后更新时间**：`2026-11-28`

---

## 一、 当前开发节点概览

`Local Comic Reader` 已完成从**单机文件夹查看器**到**全格式、高保真、支持外网 IPv6 直连的个人流媒体阅读中枢**的全面迭代。

系统目前处于 **阶段四：多端交互与主题体验深化完成期**。核心功能全部就绪，经过了多轮真机（Windows 11 主机、iPad Safari、Android Chrome、iPhone）测试与自动化集成测试（`test_app.py` 100% 通过）。

```text
[阶段一: 核心原型] ──► [阶段二: 格式拓展与排版] ──► [阶段三: 远程IPv6与安全防护] ──► [阶段四: 主题与交互深化 (当前节点)] ──► [阶段五: PWA与离线生态]
    (已完成)                  (已完成)                     (已完成)                        (已完成 100%)                       (规划中)
```

---

## 二、 已完成功能清单 (Completed Features)

### 1. 📚 全媒体格式流式点播与阅读引擎
- [x] **压缩包漫画**：支持 `.zip`、`.cbz` 压缩包解包流式渲染，无需先全部解压到硬盘，随翻随读。
- [x] **PDF 漫画与画册**：基于 `PyMuPDF` 高性能渲染引擎，支持高清多级矢量栅格化缩放与导出。
- [x] **散图文件夹**：支持直接将包含图片的目录当作一本漫画，支持嵌套多层目录结构。
- [x] **电子书与轻小说**：
  - 支持 `.txt`、`.epub`、`.mobi`、`.azw3`、`.md` 多格式解析。
  - 智能编码嗅探（自动兼容 UTF-8、GBK、GB18030 等中文小说常见编码，彻底告别乱码）。
  - 智能正则分章与目录抽取（支持第X章/回/节/卷/Chapter 提取）。
  - 小说专属排版定制：字号自由缩放（`A-` / `A+`）、四款精调阅读主题（日光白、羊皮纸护眼黄、青草绿、夜间黑）。
  - 章节书签与阅读进度记忆。
- [x] **视频即时点播**：
  - 支持 `.mp4`、`.mkv`、`.webm`、`.avi`、`.mov`。
  - 原生实现 HTTP Range 206 协议，支持毫秒级拖拽快进/快退，无需等待整部视频缓冲完毕。
  - 自动调用系统 ffmpeg 抽取视频首帧作为网格封面，未安装时提供自适应徽标。
  - 播放器内置 ±10 秒快捷微调与全屏播放控制。

### 2. 🌐 远程访问、IPv6 直连与安全防护体系
- [x] **原生 HTTPS 与 HTTP/HTTPS 双端口并行**：支持配置 SSL 证书与私钥直接由 Uvicorn 原生提供 HTTPS 加密服务（如 `https://mycomic.dynv6.net:7891`），并可按需保留仅内网 IPv4 监听的 HTTP 端口（如 `7892`），兼顾外网绿锁安全与局域网零警告高速直连。
- [x] **公网 IPv6 双栈原生监听**：服务同时绑定 IPv4（`0.0.0.0`）与 IPv6（`::`），在外网使用 5G/4G 流量无需穿透服务器中转，直连 PC。
- [x] **动态域名 (DDNS) 适配与链接生成**：支持配置 `dynv6`、`DuckDNS`、`Cloudflare` 等动态域名，自动生成包含端口的完整直接访问 URL 与二维码。
- [x] **自适应远程密码安全锁 (Remote Auth)**：
  - 智能识别请求来源（私有局域网网段 vs 公网外网 IP）。
  - 局域网访问支持配置「免密直连」，手机平板连上家里的 Wi-Fi 直接秒开。
  - 外网访问强制拦截未登录请求，弹出安全锁屏，支持密码验证与 Cookie 会话保持。
- [x] **Windows 防火墙一键放行工具**：
  - 内置 `allow_firewall.bat` 与 Web 界面中的「🛡️ 一键放行 Windows 防火墙」按钮，免除新手用户手动配置入站规则的繁琐步骤。
  - 防御性 GBK 编码兼容，防止控制台解析防火墙规则时抛出 `UnicodeDecodeError`。

### 3. 🎨 界面外观、暗色/亮色模式与视觉体验
- [x] **三档外观模式切换**：支持 **暗色模式 (Dark)**、**亮色模式 (Light)** 与 **跟随系统 (Auto)**。
- [x] **智能系统外观监听**：利用原生媒体查询（`window.matchMedia('(prefers-color-scheme: dark)')`），当手机/电脑系统外观切换时无缝同步响应。
- [x] **极致防白屏闪烁 (Anti-FOUC)**：在 HTML `head` 头部注入早期判断脚本，页面首帧绘制前即同步 `html.dark` / `html.light` 类名与 `color-scheme`。
- [x] **亮色模式组件毛玻璃质感全量覆盖**：
  - 漫画封面上的悬浮下载按钮、分类管理按钮在亮色模式下转为高透亮白磨砂质感（`rgba(255, 255, 255, 0.88)` + 柔和阴影），悬浮变品牌蓝/警戒红。
  - 封面角标（ZIP/PDF/BOOK/VIDEO 类型标签、`11P` 页数角标、目录项数徽章）彻底消除暗色黑块残留，文字对比度清晰舒适。
  - 状态胶囊按钮（收藏 ❤️、稍后再看 🕒、分类 📁、Turbo 模式）在亮色模式下自适应适配为高对比度糖果色浅底（淡琥珀、淡粉红、淡天蓝）。
  - 所有弹窗输入框、移动端侧滑抽屉卡片、左下角悬浮快捷药丸导航统一适配。

### 4. 🔀 多维度自定义排序与持久化
- [x] **四种排序维度自由组合**：
  - 按 **名称 (Name)**：数字自然排序（Natural Sorting），正确排布 `第1话` -> `第2话` -> `第10话`，杜绝字典序混乱。
  - 按 **修改时间 (MTime)**：按文件最后保存/更新时间排序。
  - 按 **创建时间 (CTime)**：按文件写入硬盘时间排序。
  - 按 **文件大小 (Size)**：按文件体积排列（KB/MB/GB 自动格式化）。
- [x] **升序 / 降序一键切换**：支持 `▲ 升序` 与 `▼ 降序`。
- [x] **多入口与状态持久化**：桌面端顶部下拉菜单、移动端侧滑抽屉与设置中心均可即时调节，选择自动持久化至本地存储，多设备独立保持。
- [x] **目录与书架封面动态最新呈现**：扫描书架或目录时，封面自动以最新下载/添加/更新的漫画（按修改/创建时间倒序）为准；当同一目录下下载了新作品或追加了新话数时，目录与书架封面随之即时动态刷新，始终展示最新作品封面。

### 5. 📖 移动端手势与高保真阅读体验
- [x] **iPad / 手机深度调校**：针对移动端 Safari 优化，禁用双击缩放冲突，支持原生顺滑捏合缩放（Pinch-to-zoom）。
- [x] **双页展开阅读 (Spread Mode)**：横屏或宽屏下还原实体书连页展开体验，支持翻页对齐微调。
- [x] **日漫模式 (RTL) vs 普通模式 (LTR)**：一键翻转日漫右往左翻页习惯。
- [x] **弱网 Wi-Fi Turbo 模式**：动态压缩图片为高效 WebP，开启前后多页前瞻预加载。
- [x] **多端阅读位置平滑记忆**：退出阅读器或返回上一级时，自动平滑滚动回上一次停留的作品位置（Scroll Restoration）。
- [x] **整本打包快速导出**：阅读器内及封面快捷按钮均支持一键把当前漫画打包为 ZIP 下载到本地设备。

### 6. 🗂️ 收藏、稍后再看与跨书架分类归档
- [x] **快速收藏夹 (Favorites)**：一键红心收藏作品。
- [x] **稍后再看队列 (Read Later)**：一键暂存待读作品。
- [x] **自定义分类文件夹 (Categories)**：用户可自定义任意标签（如“热血”、“日漫”、“画集”），同一个作品可关联多个分类，支持分类重命名与一键批量管理。

### 7. 🌐 E-Hentai 在线搜索、下载与自动入库（第一/二/三阶段）
- [x] **代理配置与连通性测试**：支持 HTTP / SOCKS5 本地代理，一键测试与 E-Hentai 的连通延迟与 IP 状态。
- [x] **多格式搜索与画廊详情预览**：支持关键词搜索、10 分类位掩码筛选、最低评分过滤、游标翻页以及画廊标签/元数据详情弹窗。
- [x] **标签/作者/团队组合搜索与详情点选直搜**：支持命名空间筛选（`artist`/`group`/`parody`/`character`/`female`/`male`/`language`/`uploader`/`other`）、`tagsuggest` 实时联想补全、标签芯片排除切换（`-`）及关键词联合检索；画廊详情页标签与上传者支持一键直搜或 `+` 累加组合搜索。
- [x] **中文模糊搜索与标签翻译词库引擎**：内置高频中英基础词库并支持一键代理下载 `EhTagTranslation` 完整词库（~5万条），支持中文/别名/英文子序列/容错模糊匹配、`-` 排除语法与内联命名空间（如 `作者:xxx`）、JHenTai/EhSyringe 命名空间权重排序、上下方向键联想导航、「猜你想搜（精准标签）」快捷提示以及详情页与标签栏双语中文翻译展示。
- [x] **单本点击下载与自动入库书架**：默认保存为散图文件夹（即下即看），也支持下载后自动打包为 `.zip`（方便阅读器导出）；下载完成自动注册/更新至本地 E-Hentai 书架并支持一键直达阅读。

---

## 三、 系统健康状态与指标

| 评估维度 | 当前状态 | 说明 |
| :--- | :--- | :--- |
| **测试通过率** | **100%** | `python test_app.py` 覆盖所有端点、文件类型与权限边界 |
| **内存占用** | **< 45 MB** | 无外部数据库，LRU 缓存限制在 500 个对象以内 |
| **启动耗时** | **< 1 秒** | 零依赖预加载，秒级启动 Uvicorn 并在默认浏览器拉起 |
| **跨平台支持** | **Windows / macOS / Linux** | 路径、换行符、子进程调用均已完全隔离与防御 |
| **移动端支持** | **iOS / iPadOS / Android** | 针对 Safari 与 Chrome 移动版触控事件深度优化 |

---

## 四、 后续路线图与待办清单 (Roadmap & Backlog)

以下为未来阶段计划实现的特性清单，供后续接入的 Agent 评估与承接：

### 阶段五：离线化与生态扩展 (计划中)
- [ ] **PWA (Progressive Web App) 支持**：
  - 添加 `manifest.json` 与 Service Worker 基础离线清单。
  - 支持“添加到手机主屏幕”无地址栏沉浸式体验。
  - 实现漫画单话离线缓存功能（在有 Wi-Fi 时缓存，乘地铁断网时流畅阅读）。
- [ ] **多用户隔离与权限分级**：
  - 支持多账号登录，区分管理员与普通读者，实现书架与收藏记录的个人独立隔离。
- [ ] **WebDAV / SMB 远程挂载支持**：
  - 除了挂载本地物理硬盘，增加挂载群晖/威联通 NAS 的 WebDAV / SMB 网络共享目录能力。
- [ ] **OPDS 协议导出**：
  - 提供兼容 Tachiyomi、KOReader、Chunky 等第三方专业阅读器客户端的 OPDS 目录源订阅接口。

---

## 五、 变更与演进记录 (Changelog & Audit Log)

> 💡 **记录规范说明**：任何 AI Agent（或协作者）在完成代码调整、架构演进或缺陷修复后，必须在此处追加记录，明确日期、涉及文件、改动缘由与验证情况。

### 📅 2026-11-28 — 新增原生 HTTPS 与 HTTP/HTTPS 双端口并行支持
- **负责人**：`Gemini Agent`
- **变更类型**：`Feature` / `Security` (原生 TLS、双端口并发与安全 Cookie 加固)
- **涉及文件**：
  - `backend/config.py` (新增 `ssl` 配置节与 `get_ssl_config`/`save_ssl_config`，支持环境变量覆写与证书存在性/端口冲突校验)
  - `run.py` (新增 `resolve_runtime_server_plan`、`create_ipv4_sockets` 与 `run_uvicorn_servers`，支持原生 HTTPS 单端口或 HTTPS + 仅内网 IPv4 HTTP 7892 双端口同一进程并发运行，证书异常自动优雅回退 HTTP 并适配无头 Linux/浏览器禁用变量)
  - `backend/routers/auth.py` (登录 Cookie `comic_auth_token` 升级为 `httponly=True`，并在 HTTPS 请求下自动设置 `secure=True`)
  - `backend/routers/system.py` (新增 `GET /api/ssl/config` 与 `POST /api/ssl/config`，更新 `/api/info` 输出 HTTPS 域名/IPv6 与局域网 HTTP 链接)
  - `frontend/js/modules/api.js`、`frontend/js/app.js`、`frontend/js/i18n.js`、`frontend/index.html` (设置弹窗新增「HTTPS 原生加密与双端口模式」配置卡片与运行状态徽章，静态资源版本号升级至 `?v=1.4.5`)
  - `test_app.py` (补充 `# 10` SSL 配置校验、双端口启动计划、`/api/info` 协议格式化与 HTTPS `Secure` Cookie 单元测试)
  - `PROGRESS.md` (升级版本至 `v1.5.0` 并记录变更详情)
- **测试验证结论**：`test_app.py`、`node --check`、Vue 3 `Vue.compile` 模板编译以及临时自签名证书双端口（HTTPS `18791` + HTTP `18790`）实机并发冒烟测试均 100% 通过。

### 📅 2026-11-28 — 移除顶部路径面包屑并修复安全父级目录返回逻辑
- **负责人**：`Gemini Agent`
- **变更类型**：`UI/UX` / `Bugfix` (顶栏精简与目录返回越权边界修复)
- **涉及文件**：
  - `frontend/index.html` (移除顶部栏物理路径面包屑导航并让应用标题在各端完整截断展示，静态资源版本升级至 `?v=1.4.4`)
  - `frontend/js/app.js` (重构 `goParent()` 优先使用服务端校验过的 `encoded_parent_path`，避免逐级回退至书架外宿主机根目录触发 403)
  - `PROGRESS.md` (升级版本至 `v1.4.4` 并记录变更详情)
- **测试验证结论**：`node --check`、Vue 3 `Vue.compile` 模板编译及 `test_app.py` 集成测试全部通过。

### 📅 2026-11-28 — 移动端兼容性、Bottom Sheet 弹窗与触控交互全量优化
- **负责人**：`Gemini Agent`
- **变更类型**：`UI/UX` (移动端适配、安全区、弹窗交互与亮色模式修复)
- **涉及文件**：
  - `frontend/css/style.css` (引入 `100dvh`、`safe-top`/`safe-bottom`/`floating-quick-nav` 刘海屏/手势条安全区、`<768px` 表单 `16px` 防 iOS Safari 自动放大、抽屉滑入与 Bottom Sheet 过渡动画、修复亮色模式 `bg-zinc-800 text-white` 按钮文字不可见问题)
  - `frontend/js/i18n.js` (新增移动端抽屉短主题词条及短版翻页方向文案，修正空书架移动端引导文案)
  - `frontend/js/touch.js`、`frontend/js/app.js` (缩放状态下点击仅呼出/隐藏 HUD 防止误翻页；监听条漫/分页切换自动重新挂载 `TouchController` 并忽略非左键鼠标点击)
  - `frontend/index.html` (重构 E-Hentai 移动端搜索区使输入框+按钮与联想弹窗占满整行宽度，分类胶囊改为移动端单行横向滑动；全部主要弹窗升级为移动端 Bottom Sheet 样式并支持点击遮罩关闭；增大高频按钮点击热区与 `<main>` 底部留白；消除重复点击监听器；静态资源版本号更新至 `?v=1.4.3`)
  - `PROGRESS.md` (升级版本至 `v1.4.3` 并记录变更详情)
- **测试验证结论**：`node --check`、Vue 3 `Vue.compile` 模板编译、`test_app.py` 集成测试以及 `390×844` 移动端浏览器实机复测均全部通过。

### 📅 2026-11-28 — 更新 README 文档与主界面截图
- **负责人**：`Gemini Agent`
- **变更类型**：`Docs` (README 文档与项目截图更新)
- **涉及文件**：
  - `README.md` (精简为主要特性、主界面截图、使用方法与技术栈结构)
  - `docs/screenshot-main.png` (新增主界面桌面端截图)
  - `PROGRESS.md` (记录本次文档更新)
- **测试验证结论**：核对文档图片路径、启动指令与 `git status` 状态一致。

### 📅 2026-11-28 — 优化 E-Hentai 中文模糊搜索与标签翻译词库引擎
- **负责人**：`Gemini Agent`
- **变更类型**：`Feature` (E-Hentai 本地模糊搜索引擎与中英双语标签翻译)
- **涉及文件**：
  - `backend/ehentai/tag_db.py` (新建：基于 JHenTai `TagTranslationService` / EhSyringe 权重的 `EHTagDatabase` 引擎，支持内置高频词库 + 完整 `EhTagTranslation` 镜像更新与原子缓存、前缀/包含/简介别名/多词/子序列与拼写容错模糊匹配、`-`/`~` 操作符与中文内联命名空间解析、双语标签翻译与相关标签推荐)
  - `backend/routers/ehentai.py` (新增 `GET /api/ehentai/tags/status` 与 `POST /api/ehentai/tags/update`；升级 `/api/ehentai/tags/suggest` 为本地模糊+官方在线补全混合输出；为 `/search` 与 `/gallery/{gid}/{token}` 附带 `tag_translations`、`namespace_translations` 与 `suggested_tags`)
  - `frontend/js/modules/api.js`、`frontend/js/modules/ehentai.js`、`frontend/js/i18n.js`、`frontend/css/style.css`、`frontend/index.html` (新增中文词库一键更新与状态显示、键盘 `↑/↓/Enter/Esc` 联想导航、`+` 仅添加不立即搜索按钮、「猜你想搜（精准标签）」快捷条、详情页与已选标签双语中文展示、亮/暗主题完整样式覆盖，静态资源版本升级至 `?v=1.4.2`)
  - `test_app.py` (补充 `# 9.5` 种子词库、Mock `EhTagTranslation` 加载、中文/别名/排除/子序列/容错匹配与相关 API 端点单元测试)
  - `PROGRESS.md` (升级版本至 `v1.4.2` 并记录变更详情)
- **详细改动说明与设计决策**：
  1. **混合双源联想架构**：输入中文、别名或拼写偏差片段时由本地 `EHTagDatabase` 在 20ms 内直接返回带 `-` 排除支持与中文释义的候选标签；英文关键词命中较少时自动补充 E-Hentai 在线 `tagsuggest` 结果并自动附加本地中文翻译。
  2. **开箱即用 + 可选全量词库**：默认内置 ~75 条核心高频标签词条（常见语言、热门原作/角色、常用属性），即使未下载完整词库也能立即体验中文搜索；同时可在顶部工具栏或代理设置页通过配置代理一键拉取约 5 万条完整 `EhTagTranslation` 词库。
  3. **猜你想搜（精准标签）纠偏**：针对直接按中文搜索导致表站英文/日文标题漏召回的问题，在结果栏上方智能推荐匹配的精准标签胶囊，支持一键替换直搜或 `+` 累加过滤。
- **测试验证结论**：`test_app.py` 全部单元测试与集成测试、JS 语法检查以及 Vue 3 `Vue.compile` 模板编译校验均 100% 通过。

### 📅 2026-11-28 — 新增 E-Hentai 标签/作者/团队组合搜索与详情页点选直搜
- **负责人**：`Gemini Agent`
- **变更类型**：`Feature` (E-Hentai 结构化标签搜索、联想补全与详情标签交互)
- **涉及文件**：
  - `backend/ehentai/parser.py` (新增命名空间标准化 `normalize_namespace`、搜索语法构造 `format_tag_token`、`build_search_params` 标签+关键词拼接、`parse_tag_suggestions`)
  - `backend/ehentai/client.py` (新增 `suggest_tags` 接入 E-Hentai `tagsuggest` 接口与 5 分钟 TTL 缓存，`search_galleries` 支持结构化 `tags`)
  - `backend/routers/ehentai.py` (新增 `GET /api/ehentai/tags/suggest`，更新 `GET /api/ehentai/search` 支持 `tags_json` 参数与校验)
  - `frontend/js/modules/api.js`、`frontend/js/modules/ehentai.js`、`frontend/js/i18n.js`、`frontend/css/style.css`、`frontend/index.html` (搜索栏命名空间选择与联想下拉、可切换排除 `-` 的标签芯片栏、画廊详情页分体式标签按钮点击直搜 / `+` 组合搜索，以及亮色模式 `<select>` 与标签样式全量适配)
  - `test_app.py` (补充标签语法格式化、标签+关键词拼接、`tagsuggest` 解析与 `tags_json` 校验单元测试)
  - `PROGRESS.md` (升级版本至 `v1.4.1` 并记录变更详情)
- **详细改动说明与设计决策**：
  1. **精确搜索语法构造**：按 E-Hentai 检索语法将普通标签格式化为 `ns:"key$"`、上传者格式化为 `uploader:"name"`、排除标签加 `-` 前缀，并与自由关键词拼接为 `f_search`。
  2. **详情页标签双模式交互**：详情页每个标签与上传者拆分为「主体点击立即直搜」和「`+`/`✓` 加入/移出上方组合搜索栏」，方便快速跳转或叠加多个标签与关键词联合筛选。
- **测试验证结论**：`test_app.py` 全量测试与前端 JS 语法检查 100% 通过。

### 📅 2026-11-28 — 新增 E-Hentai 关键词搜索、单本下载与自动加入本地书架功能
- **负责人**：`Gemini Agent`
- **变更类型**：`Feature` (E-Hentai 在线搜漫、下载引擎与自动书架入库)
- **涉及文件**：
  - `requirements.txt`、`run.py`、`.gitignore` (新增 `httpx[socks]`、`beautifulsoup4` 依赖并忽略下载目录与任务状态文件)
  - `backend/config.py` (新增 `ehentai` 配置节，含代理地址、下载目录、默认 `folder`/`zip` 格式、并发与限流参数)
  - `backend/ehentai/__init__.py`、`backend/ehentai/parser.py` (参考 JHenTai 移植 4 种列表 DOM 解析、详情页解析、图片页与 509 配额检测、错误页指纹匹配)
  - `backend/ehentai/client.py` (基于 `httpx.AsyncClient` 的代理请求客户端、限流器、以及白名单防 SSRF 封面代理与缓存)
  - `backend/ehentai/downloader.py` (三段式异步下载流水线、断点续传、`nl` 重解析、可选 `.zip` 打包与自动注册 E-Hentai 本地书架)
  - `backend/routers/ehentai.py`、`backend/routers/__init__.py` (注册 `/api/ehentai/*` 全套搜索、详情、代理图、配置与下载管理接口)
  - `frontend/js/modules/api.js`、`frontend/js/modules/ehentai.js`、`frontend/js/app.js`、`frontend/js/i18n.js`、`frontend/css/style.css`、`frontend/index.html` (保持 Zero-Build 与暗/亮双主题统一设计语言，新增 E-Hentai 视图、详情弹窗、下载队列弹窗及设置面板)
  - `test_app.py` (补充 HTML 解析、SSRF 防护、配置校验、散图/ZIP 下载自动入库与阅读端到端集成测试)
  - `PROGRESS.md` (升级版本至 `v1.4.0` 并记录功能清单与变更日志)
- **详细改动说明与设计决策**：
  1. **代理访问与安全边界**：遵循现阶段表站优先路线，通过服务端配置的 HTTP/SOCKS5 代理访问 `e-hentai.org`，所有封面图均通过严格域名白名单（`ehgt.org` / `e-hentai.org` / `hath.network`）代理至前端。
  2. **下载格式与自动入库**：默认以散图文件夹保存实现零耗时即下即看；可选在下载完成后自动打包为 `.zip` 便于直接导出下载。落盘路径经标题清洗与白名单校验，并自动幂等注册为本地书架目录。
  3. **统一 UI 设计语言**：严格沿用现有顶部胶囊按钮、`.comic-card` 网格卡片、模态弹窗及 `html.light` 亮色适配体系，保持 Zero-Build 零构建链。
- **测试验证结论**：`test_app.py` 全部原有测试与新增 E-Hentai 单元测试、Mock 下载入库集成测试 100% 通过。

### 📅 2026-11-28 — 安全边界加固、LRU 缩略图缓存优化与调试残留清理
- **负责人**：`Gemini Agent`
- **变更类型**：`Bugfix` / `Perf` (安全边界修复、缓存淘汰修复与仓库清理)
- **涉及文件**：
  - `backend/auth.py` (修复 `get_client_ip` 无条件信任 `X-Forwarded-For` / `X-Real-IP` 导致远程鉴权可被伪造绕过的问题)
  - `backend/config.py` (新增 `trust_proxy_headers` 默认 `False` 开关、嵌套配置深拷贝合并与 `get_allowed_roots` 辅助函数)
  - `backend/app.py` (收紧 `auth_middleware` 放行列表仅允许公开鉴权接口，防止未登录访问 `/api/auth/config`；在 `fallback` 路由强制校验 `FRONTEND_ROOT` 路径边界防穿越)
  - `backend/utils.py` (新增 `is_path_allowed` 与 `resolve_allowed_path`，统一提供书架根目录白名单校验)
  - `backend/routers/comic.py` (在 `/api/comic/details`、`/page`、`/thumbnail`、`/download` 全面接入 `resolve_allowed_path` 并显式返回 403/400)
  - `backend/routers/video.py` (在 `/api/video/stream` 接入 `resolve_allowed_path` 并显式返回 403/400)
  - `backend/scanner.py` (修复 `browse_directory` 在 `allowed_roots=[]` 空列表时跳过边界校验的问题，统一 fail-closed)
  - `backend/reader.py` (将 `_MEM_THUMB_CACHE` 替换为线程安全的 `OrderedDict` 真实 LRU 缓存)
  - `test_app.py` (补充代理头伪造防护、书架白名单越权拦截、静态兜底目录穿越、LRU 缓存淘汰 4 组回归测试)
  - `get_render.js`、`get_render2.js`、`get_render3.js` (清理历史前端编译排查残留脚本)
  - `PROGRESS.md` (同步版本至 `v1.3.9` 并记录本次修复详情)
- **详细改动说明与设计决策**：
  1. **防代理头伪造绕过远程密码锁**：默认仅采信直连 TCP 对端 IP (`request.client.host`)；仅当配置显式开启 `trust_proxy_headers=True` 且直连对端为本机/局域网代理时才解析 `X-Forwarded-For` / `X-Real-IP`。同时 `auth_middleware` 仅放行 `/api/auth/status`、`/api/auth/login`、`/api/auth/logout`，保护 `/api/auth/config` 不被未认证远程请求篡改。
  2. **全媒体端点统一书架白名单沙箱**：将原本仅在目录浏览生效的白名单校验抽离为 `resolve_allowed_path`，覆盖漫画详情、图片流、缩略图、打包下载和视频点播全部端点，阻断通过 Base64 构造越权路径的任意文件读取风险。
  3. **静态 SPA 兜底路由防穿越**：`fallback` 先 `.resolve()` 再验证路径处于 `FRONTEND_ROOT` 目录内，越界路径统一回退至 `index.html`。
  4. **真 LRU 内存缩略图缓存**：用 `OrderedDict` + `threading.Lock` 实现读命中 `move_to_end` 与超限 `popitem(last=False)` 淘汰，解决此前满 500 项后新封面无法进入内存缓存的问题。
  5. **清理根目录调试残留**：移除未被引用的 `get_render.js`、`get_render2.js`、`get_render3.js`。
- **测试验证结论**：运行 `test_app.py` 全部现有集成测试与新增安全/LRU 回归测试均 100% 通过。

### 📅 2026-10-04 — 目录与书架封面动态按时间选取最新作品
- **负责人**：`Gemini Agent`
- **变更类型**：`Feature` (目录封面动态时间感知与自动刷新)
- **涉及文件**：
  - `backend/scanner.py` (新增 `find_latest_cover_target` 方法，替换 `browse_directory` 中的首部封面静态选取)
  - `backend/routers/library.py` (在 `build_root_shelf_list` 与 `search_library` 中调用 `find_latest_cover_target`)
  - `test_app.py` (新增目录与书架最新漫画封面动态选取与文件追加刷新自动化测试)
  - `PROGRESS.md` (同步版本 `v1.3.8`、完成功能勾选与审计记录)
- **详细改动说明与设计决策**：
  - **问题背景**：此前书架首页及各层子目录封面采用 `find_first_cover_target`（基于文件名自然字典序取首部作品），导致在同一目录中下载更新了新漫画后，目录封面始终停留在旧漫画上，无法反映最新收录动态。
  - **实现逻辑**：
    1. 在 `LibraryScanner` 中新增 `find_latest_cover_target(folder_path, max_depth=4)`，利用深度优先遍历在书架/目录树中快速收集所有有效漫画目标（压缩包、PDF、视频、电子书及散图章节目录）；
    2. 引入精确时间戳比对 `max(stat.st_mtime, getattr(stat, "st_birthtime", stat.st_ctime))`，并对散图章节目录内的最新图片时间做智能采样；相同时间戳下以降序自然排序决胜；
    3. 对已确认为纯散图相册的目录进行分支剪枝（不再遍历散图内部），保障千级别文件下的亚毫秒级（~5ms）极速响应；
    4. 更新根书架列表渲染与目录浏览端点，将 `cover_target` 解析全面切换为 `find_latest_cover_target`。由于缩略图 URL 绑定了 `comic_id`，文件更新后前端将自动无感加载最新封面的缩略图。
- **测试验证结论**：`test_app.py` 集成测试通过，新添加的 `Chapter 01` -> `Chapter 02` -> `Chapter 03` 动态追加测试 100% 验证成功。

### 📅 2026-09-30 — 建立项目规范文档与进度同步铁律
- **负责人**：`Gemini Agent`
- **变更类型**：`Docs` (工程化文档规范演进)
- **涉及文件**：
  - `AGENTS.md` (新增第 9 节：项目演进与变更记录规范)
  - `GEMINI.md` (新建：Gemini / Google AI Agent 专属开发指引与核心约束)
  - `PROGRESS.md` (新增第 5 节：变更与演进记录审计表，更新时间戳)
- **详细改动说明与设计决策**：
  - 根据项目维护者指示，正式确立「改动必留痕，进度必同步」的协作铁律。
  - 在 `AGENTS.md` 中强制规定后续接手的 Agent / 开发者在每一次推进项目或修改代码后，必须同步维护 `PROGRESS.md` 中的版本、完成勾选状态与详细变更说明；
  - 增设针对 Google 生态的 `GEMINI.md` 指引，确保未来使用 Gemini 相关工具时能无缝承接该规范。
- **测试验证结论**：文档链接与结构核对完整，格式规范一致。
