# ProofMargin

理解论文如何论证、方法如何运作。ProofMargin 是运行在本机的科研阅读工作台。V1.0 支持阅读和标注 PDF、编辑论文逻辑图、核验结论与证据、解析附加的 LaTeX 公式、配置自己的模型，以及在研究空间对照多篇论文。

[English](README.md) · [架构](docs/architecture.md) · [调研](docs/research.md) · [评测](docs/evaluation.md) · [贡献指南](CONTRIBUTING.md)

![ProofMargin 读取原创示例 PDF，并在原文高亮选中的表格单元格](docs/demo.png)

截图使用下方命令生成的原创两页样例。数据库备份与升级参见[部署文档](docs/deployment.md)。

## 安装和启动

需要 Python 3.11+、Node.js 22.13+、npm 和近期版本的 Chrome。Node 依赖提供本地 PDF.js 与公式渲染资源，运行时不需要 npm 常驻进程。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --omit=optional
python app.py
```

打开 [本地工作台](http://127.0.0.1:8765)。可用以下命令生成原创两页 PDF。

```sh
PYTHONPATH=tests python -c 'from pathlib import Path; from test_app import sample_pdf; Path("sample.pdf").write_bytes(sample_pdf(table=True))'
```

1. 导入 PDF 或 arXiv PDF 链接。点击逻辑图节点可高亮原文。点击页面上的文本区域可反查摘录和节点。对于已重建的表格，可在「按行列定位」使用精确标签做本地数值查询。
2. 打开「实验论证」。选中结论和实验摘录，保存核验结果、作者报告的数据、实验条件和个人判断。论文导入时生成的候选关系需要人工核验。
3. 在「LaTeX 源码」附加同一论文的本地 UTF-8 `.tex` 文件，或输入对应 arXiv 链接读取源码。显式数学环境会生成带文件名与行号的公式节点。
4. 从「模型设置」分别配置文本、推理或视觉模型。填写兼容接口的 Base URL、模型名、可选密钥和输出令牌上限。选中摘录，确认有权发送后提问。视觉模式需要额外同意发送完整页面图像。最近三轮对话只在主动勾选时随请求发送。
5. 新建研究空间并加入相关论文。选中原文摘录后创建同名比较维度。实验数值比较会核对数据集、切分、指标、单位和实验协议。研究条目和矩阵保留来源，可下载 Markdown、JSON 或 CSV。
6. 选择最多八个摘录后，可让模型生成论证、证据分析或跨论文综合草稿。引文不匹配的候选会被排除。确认所选候选后才加入逻辑图。
7. 从运行中的 Zotero Desktop 搜索并导入选中的本地 PDF 附件。启用 Zotero 设置 → 高级下的本地 API。可在「代码实现」为论文或具体节点添加 GitHub 仓库链接或固定提交的文件链接。

## 数据与部署

应用仅监听本机回环地址。默认数据库为 `data/library.sqlite3`，内含原始 PDF 和本地研究记录。可通过 `PROOFMARGIN_DATA` 和 `PORT` 更改目录和端口。停机后可复制 SQLite 文件备份。模型密钥和会话缓存存于内存，重启后需要重新配置。安装依赖、从 arXiv 下载以及向远程模型提问时需要联网。

PDF 公式、图像区域与表格重建会标为候选证据，精确数学结构适合以 LaTeX 源码核对。macOS 可启用本地 OCR 读取扫描页。复杂合并表头、重叠列、公式字形与引用格式仍可能需要手工核对。参阅 [评测记录](docs/evaluation.md) 了解已确认的失败方式。
