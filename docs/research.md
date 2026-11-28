# 上游与市场调查

2026-11-28 核查了七个公开仓库的可访问性、可见目录、许可及交付形式。质量判断依据对应提交的源码、目录、测试与许可文件。上游代码未在本机执行。

| 项目 | 实现与可复用方向 |
| --- | --- |
| [paper-dissect](https://github.com/ZhengchaoW/paper-dissect) | MIT。问题驱动的 Python 工作流和 DSL，交付静态阅读产物。页面可见 10 次提交和一个示例。参考问题到证据的建模方向。 |
| [paper-reading-skill](https://github.com/xiaofengShi/paper-reading-skill) | MIT。Node 工具与技能文档，生成离线 HTML 技术图谱。依赖锁和 doctor 提供安装检查。参考浅读与深读分层。 |
| [paper-reading-map](https://github.com/Mojiajun2022/paper-reading-map) | MIT。Python 构建器读取图 JSON 和论文摘录，仓库提供浏览器冒烟脚本、fixture、CI 和发布检查。后续可评估图交换格式。 |
| [paper-evidence-map](https://github.com/DaveKingh/paper-evidence-map) | MIT。ChatGPT 阅读分流、证据核对和路由评估，提供已知问题与引用文件。参考评测维度。 |
| [PaperDoctor](https://github.com/QinghongLin/paperdoctor) | README 标注 MIT，但其链接为空，所查提交无许可证文件，GitHub 也未识别许可证。许可证未核实，未复用代码。研究项目以手稿审阅和可操作反馈为主。 |
| [Docling](https://github.com/docling-project/docling) | MIT。模块化转换管线与结构化文档模型，提供测试、版本发布和多格式实现。优先评估可选解析适配器，单独审查所用模型。 |
| [MinerU](https://github.com/opendatalab/MinerU) | 自定义 MinerU Open Source License。多种 PDF 转换后端，提供更新记录及布局、公式与表格解析。独立评估 CPU 资源及条款后考虑适配。 |

近期 GitHub 对照包括可引用问答的 [Paperview](https://github.com/Carstenhanekamp/Paperview) 和本地论文批注及证据卡片的 [PaperLab](https://github.com/khannoussi-malek/PaperLab)。商业对照包括高亮解释与论文对话的 [Explainpaper](https://www.explainpaper.com/) 及 PDF 数据抽取和导出的 [SciSpace](https://scispace.com/extract-data)。市场样本已经提供引用问答与证据展示。ProofMargin 的产品方向是让研究者持续修订带来源的论证关系，并在后续跨论文比较中保留修订历史和实验条件。

[GitHub 同类项目](https://github.com/keithpotz/PaperLens) 与 [同名研究产品](https://paperlens.science/) 已使用 PaperLens。ProofMargin 用作当前工作名。本次实现独立开发，并将 PDF 文本抽取委托给 pdfminer.six。

## 固定提交抽查

下列维护日期取 GitHub API 的仓库推送时间（UTC）。七个仓库当日均未归档。测试入口和代码组织用于判断复用边界。

| 仓库 | 推送日期 | 提交 | 工程检查 |
| --- | --- | --- | --- |
| paper-dissect | 2026-09-11 | [163dca52](https://github.com/ZhengchaoW/paper-dissect/tree/163dca52) | 分离 TeX 展开、浮动体抽取、数学清理和静态模板构建。DSL 有层级、锚点和关系规范。适合参考互换格式，应用无需继承整条构建管线。 |
| paper-reading-skill | 2026-11-26 | [4f1191de](https://github.com/xiaofengShi/paper-reading-skill/tree/4f1191de) | npm 锁文件、安装检查和多个 Node 版本的前向验证记录。可参考运行时兼容性与技术说明结构。 |
| paper-reading-map | 2026-09-05 | [ef4537d4](https://github.com/Mojiajun2022/paper-reading-map/tree/ef4537d4) | JSON 示例与 Python 验证入口。构建器会对照原文检查引用和引文、验证主链，并在导出中处理文件碰撞。可参考其离线导出检查。 |
| paper-evidence-map | 2026-11-28 | [b5ffd7f5](https://github.com/DaveKingh/paper-evidence-map/tree/b5ffd7f5) | JSON Schema 区分已查和未查范围、Claim 类别、证据定位、支持程度和边界。结构化评分、PDF fixture 与双语工作流契约测试均可见。可参考其标注方法。 |
| PaperDoctor | 2026-07-04 | [b44221d3](https://github.com/QinghongLin/paperdoctor/tree/b44221d3) | 可见按文献、方法、主张、实验和视觉审阅拆分的技能及流程。该提交缺少可核实的代码许可和统一的数据契约。 |
| Docling | 2026-11-27 | [40e490c8](https://github.com/docling-project/docling/tree/40e490c8) | 转换器提供多格式配置和后端适配。测试包括后端和服务替身。MIT 核心项目适合重版面解析的可选对照，模型权重需逐一核查。 |
| MinerU | 2026-11-27 | [097de7f6](https://github.com/opendatalab/MinerU/tree/097de7f6) | 有单独的结构化数据提案、后处理与旧版 schema 适配、E2E 及 CPU 基准。许可证文本含 MinerU 自定义条款。未将其代码或模型纳入发行包。 |
