# ProxyFox 搜索表现查询

在 m4-shanghai 的本机用户环境运行 `tools/gsc_query.py`。脚本只请求
`webmasters.readonly`，统计对象固定为 `sc-domain:proxyfox.io` 的 Web 搜索。
`sites` 只列出该服务账号能访问的属性。网站部署不依赖这个工具。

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

先检查 `sites` 是否包含目标属性和 `siteRestrictedUser`。如果只返回空数组，
说明当前凭据没有可见属性，不能把它解读为零流量。用 `total` 确认实际读取成功。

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
"$GSC/venv/bin/python" -m pip install 'google-auth[requests]==2.63.7' 'requests==2.34.2'
"$GSC/venv/bin/python" -m pip check
```

使用 Python 3.10 或更新版本，本机测试环境为 3.13。Google Cloud 项目需要启用 Google Search Console API。
密钥固定在 `~/.config/proxyfox-gsc/service-account.json`，父目录权限 700，文件权限 600。
请使用服务账号密钥原件，不要复制到代码目录、日志、对话或 CI。不要给服务账号分配项目管理角色。

属性所有者在 Search Console 的“设置 → 用户和权限”中将此服务账号添加为受限用户。
若提示 `email not found`，先核对 Cloud 中的完整账号邮箱和启用状态，再检查 GSC 用户列表。
API 鉴权成功和属性授权成功是两个独立步骤。HTTP 403 时检查 API 是否启用和该属性的受限权限。
切勿通过授予所有者权限解决该问题。

参考 [Sites 列表](https://developers.google.com/webmaster-tools/v1/sites/list)、
[Search Analytics 查询](https://developers.google.com/webmaster-tools/v1/searchanalytics/query)
和 [GSC 用户权限](https://support.google.com/webmasters/answer/7687615)。
