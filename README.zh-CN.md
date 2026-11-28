# ProofMargin

理解论文如何论证、方法如何运作。ProofMargin v0.1 是本地单用户科研阅读工作台，支持 PDF 文件、受限的 arXiv PDF 下载、可编辑的候选关系、摘录定位以及自定义 OpenAI-compatible 模型。

## 安装与运行

需要 Python 3.11+ 和内置 PDF 阅读器的浏览器。使用 macOS 或 Linux 终端运行：

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

打开 [本地工作台](http://127.0.0.1:8765)。可按 [英文说明](README.md) 生成两页原创示例 PDF。

导入 PDF 后，选择节点可查看摘录并跳转原文页。从「当前页文本」可以反查关联节点。编辑名称、类型和关系后，刷新页面可检查持久化。章节标题和关系来自启发式规则，关系需要人工核对。

从「模型设置」填写 Base URL、模型名、密钥和输出令牌上限。每次调用需确认有权发送选中的摘录及问题。密钥仅保存在服务进程内存中，重启后重新配置。模型解释显示服务返回的令牌用量（服务提供时）。

进程监听本地回环地址。默认数据库位于 `data/library.sqlite3`。可通过 `PROOFMARGIN_DATA` 和 `PORT` 配置目录和端口，停机后可复制 SQLite 文件备份。

当前仅解析带文本层的 PDF。OCR、精确高亮、结构化公式和图表、证据矩阵、跨论文研究空间仍在路线图中。

[架构](docs/architecture.md) · [上游调研](docs/research.md) · [评测](docs/evaluation.md) · [贡献指南](CONTRIBUTING.md)
