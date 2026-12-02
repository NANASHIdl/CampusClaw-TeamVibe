"""场景测试的世界种子：两班四账号 + 资料/切片 + 智能体/技能。

只被 tests/ 使用。口令是测试假值，不是真实密钥（AGENTS.md §1.3）。
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.core.ids import new_ulid
from app.core.security import hash_password
from app.models import (
    Chunk,
    ClassRoom,
    Material,
    Membership,
    Skill,
    TutorAgent,
    TutorAgentMaterial,
    TutorAgentSkill,
    User,
)
from sqlalchemy.ext.asyncio import AsyncSession

TEST_PASSWORD = "Passw0rd!test"
# cost=12 一次约 250ms，模块级算一次供全部用例复用
_PASSWORD_HASH = hash_password(TEST_PASSWORD)

MATH_SOURCE = (
    "名称：数学解题引导\n"
    "适用条件：方程,去括号,分数,通分,面积,应用题,未知数,行程\n"
    "资料：数学\n"
    "工具：knowledge_search\n"
    "启用：是\n"
    "\n"
    "学生正在自己做数学作业。先看懂他卡在哪一步，只指出下一步该检查什么，"
    "不要算出最终得数。依据只用数学自学笔记，并标出材料标题和位置。"
)
CHINESE_SOURCE = (
    "名称：语文解题引导\n"
    "适用条件：春晓,默写,阅读,中心,作文,开头,古诗,词语\n"
    "资料：语文\n"
    "工具：knowledge_search\n"
    "启用：是\n"
    "\n"
    "学生正在背诵或改作文。先接住他已经写出的那一句，告诉他往前看哪一句，"
    "不要把下一句直接写出来。依据只用语文自学笔记。"
)

MATH_CONTENT = (
    "解方程时，去括号要把括号前的系数乘到括号内每一项，符号不要漏变。"
    "分母不同的分数先通分再加减。设未知数时优先设所求量为 x。"
)
CHINESE_CONTENT = "《春晓》默写要注意「花落知多少」一句的位置；阅读题先找中心句再概括。"
B_CLASS_CONTENT = "乙班专属口诀：移项要变号，这是乙班内部资料。"


@dataclass(frozen=True, slots=True)
class World:
    class_a: str
    class_b: str
    teacher_a: str
    student_a: str
    teacher_b: str
    student_b: str
    material_math: str
    material_chinese: str
    material_b: str
    agent_a: str
    agent_b: str
    skill_math: str
    skill_chinese: str


def _user(email: str, name: str) -> User:
    return User(
        id=new_ulid(), email=email, display_name=name, password_hash=_PASSWORD_HASH, is_active=True
    )


def _material(class_id: str, title: str, uploader: str) -> Material:
    return Material(
        id=new_ulid(),
        class_id=class_id,
        title=title,
        original_filename=f"{title}.md",
        stored_filename=f"{new_ulid()}.md",
        mime="text/markdown",
        size_bytes=100,
        status="ready",
        chunk_count=1,
        uploaded_by=uploader,
    )


def _chunk(material: Material, content: str) -> Chunk:
    return Chunk(
        id=new_ulid(),
        material_id=material.id,
        class_id=material.class_id,
        chunk_index=0,
        content=content,
        char_count=len(content),
        char_start=0,
        char_end=len(content),
    )


async def seed_world(session: AsyncSession) -> World:
    teacher_a = _user("teacher-a@campus.test", "甲班教师")
    student_a = _user("student-a@campus.test", "甲班学生")
    teacher_b = _user("teacher-b@campus.test", "乙班教师")
    student_b = _user("student-b@campus.test", "乙班学生")
    class_a = ClassRoom(id=new_ulid(), name="甲班", join_code="AAAA2345", owner_id=teacher_a.id)
    class_b = ClassRoom(id=new_ulid(), name="乙班", join_code="BBBB2345", owner_id=teacher_b.id)
    session.add_all([teacher_a, student_a, teacher_b, student_b])
    # 模型间没有 relationship，flush 不按外键排序；逐层 flush 保证插入顺序
    await session.flush()
    session.add_all([class_a, class_b])
    await session.flush()
    session.add_all(
        [
            Membership(id=new_ulid(), class_id=class_a.id, user_id=teacher_a.id, role="teacher"),
            Membership(id=new_ulid(), class_id=class_a.id, user_id=student_a.id, role="student"),
            Membership(id=new_ulid(), class_id=class_b.id, user_id=teacher_b.id, role="teacher"),
            Membership(id=new_ulid(), class_id=class_b.id, user_id=student_b.id, role="student"),
        ]
    )

    math = _material(class_a.id, "数学自学笔记", teacher_a.id)
    chinese = _material(class_a.id, "语文自学笔记", teacher_a.id)
    mat_b = _material(class_b.id, "乙班数学笔记", teacher_b.id)
    await session.flush()
    session.add_all([math, chinese, mat_b])
    await session.flush()
    session.add_all(
        [
            _chunk(math, MATH_CONTENT),
            _chunk(chinese, CHINESE_CONTENT),
            _chunk(mat_b, B_CLASS_CONTENT),
        ]
    )
    await session.flush()

    skill_math = Skill(
        id=new_ulid(),
        class_id=class_a.id,
        name="数学解题引导",
        trigger_text="方程,去括号,分数,通分,面积,应用题,未知数,行程",
        description=MATH_SOURCE.split("\n\n", 1)[1],
        tools_json='["knowledge_search"]',
        source_text=MATH_SOURCE,
        subject_text="数学",
        enabled=True,
    )
    skill_chinese = Skill(
        id=new_ulid(),
        class_id=class_a.id,
        name="语文解题引导",
        trigger_text="春晓,默写,阅读,中心,作文,开头,古诗,词语",
        description=CHINESE_SOURCE.split("\n\n", 1)[1],
        tools_json='["knowledge_search"]',
        source_text=CHINESE_SOURCE,
        subject_text="语文",
        enabled=True,
    )
    agent_a = TutorAgent(
        id=new_ulid(),
        class_id=class_a.id,
        name="甲班助教",
        prompt="你是本班的解题助教，只依据本班资料回答。",
        enabled=True,
    )
    agent_b = TutorAgent(
        id=new_ulid(), class_id=class_b.id, name="乙班助教", prompt="", enabled=True
    )
    session.add_all([skill_math, skill_chinese, agent_a, agent_b])
    await session.flush()
    session.add_all(
        [
            TutorAgentSkill(agent_id=agent_a.id, skill_id=skill_math.id),
            TutorAgentSkill(agent_id=agent_a.id, skill_id=skill_chinese.id),
            TutorAgentMaterial(agent_id=agent_a.id, material_id=math.id),
            TutorAgentMaterial(agent_id=agent_a.id, material_id=chinese.id),
            TutorAgentMaterial(agent_id=agent_b.id, material_id=mat_b.id),
        ]
    )
    await session.commit()

    return World(
        class_a=class_a.id,
        class_b=class_b.id,
        teacher_a=teacher_a.id,
        student_a=student_a.id,
        teacher_b=teacher_b.id,
        student_b=student_b.id,
        material_math=math.id,
        material_chinese=chinese.id,
        material_b=mat_b.id,
        agent_a=agent_a.id,
        agent_b=agent_b.id,
        skill_math=skill_math.id,
        skill_chinese=skill_chinese.id,
    )


async def login(client: object, email: str, *, bearer: bool = False) -> dict[str, object]:
    """走真实登录接口拿 Cookie + Bearer。client 是 httpx.AsyncClient。"""
    response = await client.post(  # type: ignore[attr-defined]
        "/api/v1/auth/login",
        json={"email": email, "password": TEST_PASSWORD},
        headers={"X-Auth-Mode": "bearer"} if bearer else {},
    )
    assert response.status_code == 200, response.text
    data: dict[str, object] = response.json()["data"]
    return data


def strip_request_id(body: dict[str, object]) -> dict[str, object]:
    """逐字节一致性比较用：request_id 每次请求必然不同。"""
    return {k: v for k, v in body.items() if k != "request_id"}


def parse_sse(text: str) -> list[tuple[str, dict[str, object]]]:
    """把 SSE 响应体解成 (event, data) 序列。"""
    events: list[tuple[str, dict[str, object]]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        name = ""
        data: dict[str, object] = {}
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line[len("event: ") :]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: ") :])
        events.append((name, data))
    return events


def stub_stream(
    chunks: list[str],
    captured: list[object] | None = None,
    fail_after: int | None = None,
    delay: float = 0.0,
) -> object:
    """确定性流式替身：记录入参、按脚本产出增量，可在第 N 片后抛 1501。"""
    from app.core.errors import ApiError, ErrorCode

    async def fake(messages: object, *, prompt_version: int | None = None) -> AsyncIterator[str]:
        if captured is not None:
            captured.append({"messages": messages, "prompt_version": prompt_version})
        if delay:
            await asyncio.sleep(delay)
        for index, chunk in enumerate(chunks):
            yield chunk
            if fail_after is not None and index == fail_after:
                raise ApiError(ErrorCode.LLM_UNREACHABLE)

    return fake


TEST_MCP_TOKEN = "test-mcp-token-not-a-real-secret"


def stub_chat(
    rounds: list[list[tuple[str, str]]],
    captured: list[object] | None = None,
) -> object:
    """非流式替身：第 N 轮按脚本返回提议 (工具引用, 参数 JSON)；空列表=不再提议。

    脚本用尽后重复最后一轮（用于「每轮都提议」的上限用例）。
    """
    from app.integrations.llm import ChatReply, ToolCall

    state = {"index": 0}

    async def fake(
        messages: object, *, tools: object = None, prompt_version: int | None = None
    ) -> ChatReply:
        if captured is not None:
            captured.append(
                {"messages": messages, "tools": tools, "prompt_version": prompt_version}
            )
        proposals = rounds[min(state["index"], len(rounds) - 1)]
        state["index"] += 1
        return ChatReply(
            content="",
            tool_calls=[
                ToolCall(id=f"call-{state['index']}-{i}", name=name, arguments=arguments)
                for i, (name, arguments) in enumerate(proposals)
            ],
        )

    return fake


def load_mcp_app() -> object:
    """进程内加载仓库根 mcp-server/server.py 的 FastAPI 应用（不打真实端口）。"""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "mcp-server" / "server.py"
    spec = importlib.util.spec_from_file_location("mcp_demo_server", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.app


def mcp_asgi_client_factory() -> object:
    """替身工厂：宿主 JSON-RPC 客户端的 httpx 流量直连进程内 mcp-server 应用。"""
    import httpx

    app = load_mcp_app()

    def factory() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app))

    return factory
