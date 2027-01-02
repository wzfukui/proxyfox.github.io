# ProxyFox 官网维护

GitHub Pages 直接提供 `docs/` 中的静态文件，访问者无需 JavaScript 也能阅读正文和切换语言。HTML 是维护源。只在官网仓库改网页，插件功能与译名以相邻的 ProxyFox 仓库为准。不要把 GSC 导出、登录凭据或测试截图放进 `docs/`。

## 同一页的 12 个版本

| HTML lang / hreflang | URL 前缀 | 插件 _locales 目录 |
| --- | --- | --- |
| zh-CN | / | zh_CN |
| en | /en/ | en |
| zh-TW | /zh-tw/ | zh_TW |
| ja | /ja/ | ja |
| ko | /ko/ | ko |
| es | /es/ | es |
| pt-BR | /pt-br/ | pt_BR |
| de | /de/ | de |
| fr | /fr/ | fr |
| ru | /ru/ | ru |
| vi | /vi/ | vi |
| id | /id/ | id |

各前缀下的相对路径一致。每种语言有首页、7 篇指南、SwitchyOmega 对比、隐私政策和产品说明，共 11 个可索引页面。另有各自的 `site.webmanifest` 和不收录的 `404.html`。GitHub Pages 从根目录提供找不到页面时的默认错误页。不要改 Google 验证文件和 IndexNow 验证文件。

## 先列变更范围

1. 在官网分支上记录改动涉及的功能、版本、术语和相对路径。可用 `rg -l 'v1[.]4[.]5' docs -g '*.html'` 找相关页面。以产品说明核对技术事实，以 `../ProxyFox/_locales/<目录>/messages.json` 核对每种语言的控件名。先核对商店 API 的 PUBLISHED 版本和商店公开页，再更新上线说明。尚未发布的功能须单独标明状态。
2. 改正文时，同步检查页面标题、说明、图注、替代文本、菜单、FAQ、Open Graph、Twitter、JSON-LD 和首页清单。隐私政策生效日期与页面修改日期分开处理。官网不接收用户配置。商店链接只用固定的来源、渠道、主题和语言参数，保留历史简中后缀 `zh`。
3. 逐页对照其余 11 种语言，设备要求、端口、协议、示例、恢复失败的处理、权限和凭据保存方式逐项核对。首页的商店链接、公开版 `softwareVersion`、正式版下载链接、字节数、可见短摘要和完整 SHA-256 要一并核对。发布状态改变时，更新检查工具中的版本常量和对应规则。
4. 新增页面时，一次备齐全部语言。在 `tools/check_site.py` 的 `ROUTES` 添加相对路径，补首页入口、同语言内链和面包屑。每页 canonical 指向自己，语言菜单链接到同一篇文章。HTML 和 `docs/sitemap.xml` 都列出 12 个互相对应的地址（含自身），`x-default` 指向同篇英文页。只更新实质变化页面的 `lastmod`。
5. 校验通过后提交分支，给 Chris 审核。推送官网 main 的 docs 改动会触发站点发布及 IndexNow 工作流。预览时不要执行 `scripts/submit-indexnow.sh`。

## 检查和预览

在仓库根目录使用 Python 3.9 或更新版本，无需 API 凭据或第三方库。

```sh
python3 tools/check_site.py
# 暂存准备提交的页面后，与开发基线比较
python3 tools/check_site.py --since origin/main
git diff --cached --check
python3 -m http.server 8080 --bind 127.0.0.1 --directory docs
```

默认检查页面集合、语言菜单、站内文件与锚点、商店链接、元数据、结构化数据、站点地图和 ZIP 摘要。只检查外链格式，外部网站的响应和锚点需另行核验。`--since` 用 Git 比较相同路径的 12 个版本，未跟踪的新文件需先暂存。只改个别语言的拼写也会被提示，核实后在评审中注明原因，无需为通过检查去改其他语言。工具无法判断翻译是否准确或各语种含义是否相同。

用本地 Chrome 检查桌面和窄屏。重点看德语、俄语、法语的长标题、按钮和表格，检查印尼语手机提示、当前语言高亮、键盘退出菜单、FAQ 展开、切换语言后是否仍在同篇文章。表格和代码块允许在自身区域横向滚动，整页不应横向滚动。

## 成本

一篇新增或重写的文章需要一份定稿和 11 份本地化复核，另有 12 组元数据、链接和布局验收。全站有 132 个可索引页面。单改一处版本状态也可能影响首页、产品说明、隐私和多篇指南。先列出受影响的页面，再按语言分工，最后由一人核对全站事实和链接。共用的布局与交互尽量放在 `docs/css/styles.css` 和 `docs/js/main.js`。
