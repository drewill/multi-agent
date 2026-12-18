"""按题校验资料依据，并把有来源的练习写入原有任务结构。"""
from schemas.planner_schemas import TaskDraft


def bind_sources(report, turns):
    by_question = {}
    for turn in turns:
        pool = by_question.setdefault(turn["number"], {})
        for source in turn.get("citations") or []:
            pool[source["chunk_id"]] = source

    for feedback in report["question_feedback"]:
        pool = by_question.get(feedback["question_number"], {})
        verified = []
        seen = set()
        for match in feedback.pop("pdf_support", []):
            key = match["chunk_id"]
            reason = match["reason"].strip()
            if key in pool and key not in seen and reason:
                verified.append({"chunk_id": key, "reason": reason})
                seen.add(key)
        feedback["pdf_support"] = verified
        if (verified and feedback["level"] in ("基本掌握", "需要加强")
                and feedback["gaps"].strip() and not report["weak_points"]):
            report["weak_points"].append(feedback["gaps"].strip())


def practice_items(report, turns):
    # 仅使用本场面试同题的已保存片段，文件名和页码不交给模型生成。
    pool = {(t.question_number, c["chunk_id"]): c
            for t in turns for c in (t.citations or [])}
    questions = {t.question_number: t.question for t in turns if t.kind == "main"}
    items = []
    seen = set()
    for feedback in report.get("question_feedback", []):
        number = feedback["question_number"]
        gap = feedback.get("gaps", "").strip()
        if not gap or gap in seen or feedback["level"] not in ("基本掌握", "需要加强"):
            continue
        for match in feedback.get("pdf_support", []):
            source = pool.get((number, match["chunk_id"]))
            if not source or number not in questions:
                continue
            items.append((number, questions[number], gap, source))
            seen.add(gap)
            break
    return items


def add_practice(draft, items, day_count):
    if not items:
        return
    occupied = {task.day_number for task in draft.tasks}
    free = [day for day in range(1, day_count + 1) if day not in occupied]
    for index, (number, question, gap, source) in enumerate(items):
        day = free.pop(0) if free else index % day_count + 1
        reference = f"《{source['document_name']}》第 {source['page']} 页"
        draft.tasks.append(TaskDraft(
            title=f"第 {number} 题补强练习：" + gap[:80],
            day_number=day,
            expected_output=(
                f"阅读{reference}，针对「{gap}」重新回答「{question}」。"
                "提交一段 60 秒口述稿，标出原回答遗漏的要点，并附一个具体例子。"
            ),
        ))
    draft.tasks.sort(key=lambda task: task.day_number)
