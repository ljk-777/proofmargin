# 上游与市场调查

2026-11-28 核查了七个公开仓库的可访问性、可见目录、许可及交付形式。下表的质量判断仅依据可见代码组织和测试入口，尚缺逐提交维护审计及本地执行比较。

| 项目 | 实现与可复用方向 |
| --- | --- |
| [paper-dissect](https://github.com/ZhengchaoW/paper-dissect) | MIT。问题驱动的 Python 工作流和 DSL，交付静态阅读产物。页面可见 10 次提交和一个示例。参考问题到证据的建模方向。 |
| [paper-reading-skill](https://github.com/xiaofengShi/paper-reading-skill) | MIT。Node 工具与技能文档，生成离线 HTML 技术图谱。依赖锁和 doctor 提供安装检查。参考浅读与深读分层。 |
| [paper-reading-map](https://github.com/Mojiajun2022/paper-reading-map) | MIT。Python 构建器读取图 JSON 和论文摘录，仓库提供浏览器冒烟脚本、fixture、CI 和发布检查。后续可评估图交换格式。 |
| [paper-evidence-map](https://github.com/DaveKingh/paper-evidence-map) | MIT。ChatGPT 阅读分流、证据核对和路由评估，提供已知问题与引用文件。参考评测维度。 |
| [PaperDoctor](https://github.com/QinghongLin/paperdoctor) | MIT。面向科学手稿的证据反馈研究项目，目标偏写作审阅。可参考反馈溯源，独立实现阅读工作流。 |
| [Docling](https://github.com/docling-project/docling) | MIT。模块化转换管线与结构化文档模型，提供测试、版本发布和多格式实现。优先评估可选解析适配器，单独审查所用模型。 |
| [MinerU](https://github.com/opendatalab/MinerU) | 自定义 MinerU Open Source License。多种 PDF 转换后端，提供更新记录及布局、公式与表格解析。独立评估 CPU 资源及条款后考虑适配。 |

近期 GitHub 对照包括可引用问答的 [Paperview](https://github.com/Carstenhanekamp/Paperview) 和本地论文批注及证据卡片的 [PaperLab](https://github.com/khannoussi-malek/PaperLab)。商业对照包括高亮解释与论文对话的 [Explainpaper](https://www.explainpaper.com/) 及 PDF 数据抽取和导出的 [SciSpace](https://scispace.com/extract-data)。市场样本已经提供引用问答与证据展示。ProofMargin 的产品方向是让研究者持续修订带来源的论证关系，并在后续跨论文比较中保留修订历史和实验条件。

[GitHub 同类项目](https://github.com/keithpotz/PaperLens) 与 [同名研究产品](https://paperlens.science/) 已使用 PaperLens。ProofMargin 用作当前工作名。本次实现独立开发，并将 PDF 文本抽取委托给 pdfminer.six。
