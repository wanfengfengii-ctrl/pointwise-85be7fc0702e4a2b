# 榕桥推理讲习课

教师录入题卡与答案单，值班员依席表开轮和上屏，学员逐题交卷。教师结课后按实显内容和首次受理的类别复盘。同一道题可以由两张单独不足以解题的卡共同解出。

## 运行

使用 Python 3.11 标准库，从项目根目录执行。

```sh
python3 -B check_project.py
python3 -B -m classroom.http demo
```

标准回归入口由运行平台提供。也可以直接执行完整套件 `python3 -B -m unittest discover -s tests -t .`。演示在临时目录启动两端并走完真实 HTTP 请求，输出实际封存的复盘。日常运行时分别启动屏端和课堂服务。

```sh
python3 -B -m classroom.http screen --db screen.sqlite3 --port 8766
python3 -B -m classroom.http classroom --db classroom.sqlite3 --port 8765 --screen http://127.0.0.1:8766
```

两个服务监听本机回环地址。屏端端口供课堂服务使用，两端必须配对使用同一场课堂的库。课堂启动时输出样例修订号。两端都可用原路径重启。启动会补齐库结构，只安装一次样例 `examples/lesson.json`，保留后续修订和结课数据。

## 请求

对课堂端发送 JSON 对象，使用 `POST` 和 `Content-Type: application/json`。标签和操作号是区分大小写的非空字符串，轮号和修订号为正整数。`examples/day.json` 按一天课例列出请求，`$sample_revision`、`$round_id` 和 `$review_id` 在演示时替换为当前值。

| 路径 | 请求字段 | 成功结果 |
| --- | --- | --- |
| `/save_lesson` | `lesson_id`, `questions`, `cards` | `revision_id` |
| `/open` | `revision_id`, `seats` | `round_id`, `revision_id`, `freeze_id` |
| `/show` | `round_id`, `card_id`, `operation_id` | `status: shown` 和 `event` |
| `/screen` | `round_id` | `events` 及最近实显 `current`，空屏时为 `null` |
| `/submit` | `round_id`, `seat_id`, `question_id`, `choice`, `operation_id` | `status: accepted` 和 `receipt` |
| `/lookup` | `round_id`, `operation_id` | 原受理结果或待核 |
| `/close` | `round_id` | `status: closed` 和 `review_id` |
| `/get_review` | `review_id` | 固定复盘 |

课稿的 `questions` 每项含 `question_id`、`prompt`、`options`、`answer`。`cards` 每项含 `card_id`、`text` 和按题号键入的 `constraints`。候选不得为空或重复，答案须属于原候选。每条约束须引用本稿题号，只保留本题候选且保留标准答案。开轮后按该修订读取题卡和评分依据，保存编辑会取得新修订。

实际画面以屏端提交为准，排队和课堂回包不算实显。轨迹保留 `sequence`、原操作号、卡号、显示文案和逐题约束。一张卡可跨题，同一操作只产生一项实显。实际公开的约束从该题原候选开始逐张取交集，恰余一项时记 `hinted`，其余记 `independent`。单候选题沿用同一公式。作答可以选择已被线索排除的原候选，答对得整数 1 分，选错得 0 分。

待核返回 HTTP 202 和 `status: pending`，没有首执。可用原号同参续办，答卷也可用 `lookup` 查询。在途线索影响不到题目类别时照常签发。屏端能确认画面并为受理固定次序时，按实际先后落账。迟到的旧投递在需要续办时仍使用原操作号，由课堂端重新交付。按显示和答卷两类分别核对操作号，同类操作号跨轮唯一。原号改参和另开号重复作答返回 HTTP 409。未知资源返回 404，形状错误和无效课稿返回 400。闭轮时新操作返回 409，既有结果仍可复领。

闭轮可能因待核画面或仍可能正式受理的答卷暂缓。续办后可再次关闭。复盘包含冻结稿标识、登记席序和实显轨迹。同题同分也按首执类别分别列示，每组按席序保留原选项、分数及首执出处。重复关闭或查询已封存复盘返回固定内容。
