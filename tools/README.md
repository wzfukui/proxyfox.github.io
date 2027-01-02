# Google Search Console 只读查询

在 m4-shanghai 上运行 `tools/gsc_query.py`。默认使用桌面 OAuth 和
`sc-domain:proxyfox.io`。Google 的 `webmasters.readonly` 授权覆盖所选账号
能看到的全部 GSC 属性。查询单个站点时只向 Google 请求该属性的数据。
网站部署不依赖这个工具。

## 首次授权或重新授权

在已配置的机器上，日常查询可跳过本节。需要重新授权时由账号持有人在本地桌面浏览器完成。

```sh
cd ~/code/proxyfox.github.io
PY="$HOME/.config/proxyfox-gsc/venv/bin/python"
"$PY" tools/gsc_query.py login
"$PY" tools/gsc_query.py sites
```

`login` 在随机端口监听 127.0.0.1，使用 PKCE，并打开 Google 授权页。
请在 15 分钟内选中有站点访问权的 Google 账号，只同意查看 Search Console 数据。
脚本确认有刷新令牌且可访问属性后才替换本地凭据。日常命令会自动兑换短期访问令牌，
无需打开浏览器。授权撤销或令牌失效时重新运行 `login`。

## OAuth 生产状态与令牌寿命

2027-01-02，Google Cloud 项目 `proxyfox-gsc` 的 **ProxyFox GSC Reader**
已从 Testing 切换为 **In production**。类型为 External，使用 Desktop app 客户端，
仅请求 `webmasters.readonly`。每位授权者只能查询其 Google 账号有权访问的属性。
[发布状态](https://support.google.com/cloud/answer/15549945)和 Google 的应用验证是两件事。

从 Testing 转生产后，由账号持有人重新运行一次上面的 `login` 并确认授权。
生产环境新签发的刷新令牌可长期使用，不再受 Testing 阶段的 7 天限制。
这不保证永久有效。撤销授权、长期未使用、账号策略变化等情况都可能导致令牌失效。
如遇授权失效，先检查 Google 账号的授权和属性权限，再按上面的流程重新登录。
参考 [Google 刷新令牌失效条件](https://developers.google.com/identity/protocols/oauth2#expiration)。

Google Auth Platform 的 Branding 使用以下三个公开页面。
它们独立于插件网站的导航和 sitemap，均设置了 `noindex`。
保持地址稳定，禁止在其中写入账号、凭据、属性列表或查询结果。

- [工具说明](https://proxyfox.io/gsc-reader/)
- [隐私政策](https://proxyfox.io/gsc-reader/privacy/)
- [使用条款](https://proxyfox.io/gsc-reader/terms/)

## 日常查询

```sh
cd ~/code/proxyfox.github.io
PY="$HOME/.config/proxyfox-gsc/venv/bin/python"
"$PY" tools/gsc_query.py sites
"$PY" tools/gsc_query.py total --days 28
"$PY" tools/gsc_query.py query --days 28 --limit 10
"$PY" tools/gsc_query.py page --days 28 --limit 10
"$PY" tools/gsc_query.py country --days 28 --format csv
"$PY" tools/gsc_query.py device --days 28 --format json
```

`sites` 列出当前凭据可见的全部属性和权限。空列表表示没有可见属性。
把 `siteUrl` 原样传给 `--site`。域名属性保留 `sc-domain:`，网址前缀属性保留协议和末尾的斜杠。
例如下列命令中的 example.com 需要替换成已授权的属性。

```sh
"$PY" tools/gsc_query.py total --site 'sc-domain:example.com' --days 28
"$PY" tools/gsc_query.py page --site 'https://example.com/' --limit 10
"$PY" tools/gsc_query.py sites --auth service-account
```

相同网站的域名与网址前缀属性可能覆盖相同流量，不能直接相加。
跨站对照时用相同的 `--end-date`，避免无流量站点的结束日不同。

如需与后台或手工导出对照，固定同一个截止日期。以下示例生成四份 CSV 和总量 JSON。
输出文件默认仅当前用户可读，已有文件不会被覆盖。

```sh
OUT=$(mktemp -d "$HOME/proxyfox-gsc-report.XXXXXXXX")
END=2026-12-31
"$PY" tools/gsc_query.py total --days 28 --end-date "$END" -o "$OUT/total.json"
for dim in query page country device; do
  "$PY" tools/gsc_query.py "$dim" --days 28 --end-date "$END" --format csv -o "$OUT/$dim.csv"
done
echo "$OUT"
```

- 日期按美国太平洋时间计算，首尾均计入。默认取近 31 天中最近有已定稿数据的一天为截止日，向前数 N 个日历日。零流量日可能被 Google 省略。显式指定截止日时也只取已定稿数据，最新几天可能缺失。
- `total` 独立请求无维度汇总。CTR 是比例，0.058 表示 5.8%。排名是平均排名。明细默认按点击量排序，每次最多请求 25,000 行，自动翻页至接口无更多结果或达到 `--limit`。
- Google 可能隐藏匿名查询和部分长尾行。不能把查询明细相加当作全站总量。无结果时 JSON 的 `rows` 为空，CSV 只输出表头。
- CSV 对可能触发表格公式的文本添加前置单引号。要保留原始字符串请用 JSON。按站点内部数据管理导出文件，避免放进 `docs/` 或 Git。

## 环境与权限

本机已创建独立虚拟环境。仅在需要重建时执行以下命令。

```sh
GSC="$HOME/.config/proxyfox-gsc"
umask 077
mkdir -p "$GSC"
python3 -m venv "$GSC/venv"
"$GSC/venv/bin/python" -m pip install 'google-auth[requests]==2.63.7' 'requests==2.34.2' 'google-auth-oauthlib==1.6.0'
"$GSC/venv/bin/python" -m pip check
```

使用 Python 3.10 或更新版本，本机测试环境为 3.13。Google Cloud 项目需要启用 Google Search Console API。
凭据仅存本机 `~/.config/proxyfox-gsc/`，目录权限 700，文件权限 600。
不要复制到代码目录、日志、对话或 CI，也不要提交任何站点的查询结果。

| 文件 | 用途 |
| --- | --- |
| `oauth-client.json` | 在 Google Auth Platform 创建 Desktop app 客户端后下载的原始 JSON |
| `oauth-token.json` | `login` 生成的 OAuth 凭据，包含刷新令牌 |
| `service-account.json` | 可选，只有显式使用 `--auth service-account` 时才会读取 |

### 可选的服务账号

服务账号使用独立的权限，不会继承 OAuth 用户的权限。不要给它分配项目管理角色。

属性所有者在 Search Console 的“设置 → 用户和权限”中将此服务账号添加为受限用户。
若提示 `email not found`，先核对 Cloud 中的完整账号邮箱和启用状态，再检查 GSC 用户列表。
API 鉴权成功和属性授权成功是两个独立步骤。HTTP 403 时检查 API 是否启用和该属性的受限权限。
切勿通过授予所有者权限解决该问题。

参考 [Sites 列表](https://developers.google.com/webmaster-tools/v1/sites/list)、
[Search Analytics 查询](https://developers.google.com/webmaster-tools/v1/searchanalytics/query)
和 [GSC 用户权限](https://support.google.com/webmasters/answer/7687615)。
