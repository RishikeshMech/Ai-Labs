from sqlalchemy.orm import Session
from app.models.lab import Lab, LabRequirement, LabHintDefinition, LabSkillWeight
from app.models.user import User
from datetime import datetime
import uuid

LAB_001 = {
    "code": "LAB-001",
    "title": "Build Your First AI Agent",
    "objective": "Build a functioning AI agent in n8n that can receive a chat message and respond using a connected AI model.",
    "description": "In this hands-on lab you will assemble your first AI agent in n8n. By the end, you'll have a chat-triggered agent that can hold a conversation — the same pattern used in production AI assistants. You'll learn how to wire a Chat Trigger to an AI Agent, connect a Chat Model, configure a system prompt, and run your first execution. This lab is intentionally beginner-friendly: each step builds confidence, and hints are available if you get stuck. No prior n8n experience required.",
    "instructions": """# Welcome to Your First AI Agent Lab 👋

**What you'll build:** A working AI agent that receives a chat message and replies using an AI model — live in n8n.

**How it works:**
1. The **Chat Trigger** receives the user's message.
2. The **AI Agent** orchestrates reasoning, decides what to do, and formulates a response.
3. The **Chat Model** provides the underlying intelligence (LLM).
4. A **System Prompt** tells your agent who it is and how to behave.

**Steps:**
1. Start the lab session (40 min timer begins).
2. Click **Open Lab Environment** to launch your n8n workspace (mock mode simulates this if no live n8n is connected).
3. Add a **Chat Trigger** node. This is the entry point for user messages.
4. Add an **AI Agent** node. Give it a system message that defines its personality (e.g., 'You are a helpful assistant for new AI engineers. Be encouraging and concise.').
5. Add a **Chat Model** node (e.g., OpenAI Chat Model). Configure it to point at the AI Gateway token provided by the lab (already pre-filled in mock mode).
6. Connect the Chat Model into the AI Agent's model input.
7. (Optional) Connect Chat Trigger → AI Agent if your template requires it.
8. Click **Execute Workflow** / send a test chat message in n8n.
9. Return here and watch your progress checklist update automatically. Request hints if needed — they are progressive (Level 1 → 4) and won't spoil the solution until you ask.
10. When all requirements are green and you have at least one successful execution, click **Submit** to get your score and skill update.

**Success criteria:** All 6 requirements green, one successful execution. That's it — you built an AI agent!

**Need help?** Use the **Hints** panel on the right. Level 1 appears automatically after ~3 minutes of inactivity; Levels 2-4 require you to click 'Request Next Hint' (rate-limited to one per 30s).""",
    "prerequisites": """- A modern browser (Chrome/Edge/Firefox recommended)
- No n8n or AI expertise required — we'll guide you
- Curiosity: you learn by building, not watching
- (For real AI mode) No API key needed — the lab provides a short-lived gateway token automatically; costs are capped per session""",
    "difficulty": "BEGINNER",
    "durationMinutes": 40,
    "status": "PUBLISHED",
    "maxHintLevel": 4,
    "requirements": [
        {"code": "CHAT_TRIGGER_EXISTS", "type": "NODE_EXISTS", "targetNodeType": "CHAT_TRIGGER", "weight": 10, "orderIndex": 1, "description": "Add a Chat Trigger node to receive user messages"},
        {"code": "AI_AGENT_EXISTS", "type": "NODE_EXISTS", "targetNodeType": "AI_AGENT", "weight": 20, "orderIndex": 2, "description": "Add an AI Agent node to orchestrate the conversation"},
        {"code": "CHAT_MODEL_EXISTS", "type": "NODE_EXISTS", "targetNodeType": "CHAT_MODEL", "weight": 20, "orderIndex": 3, "description": "Add a Chat Model node (OpenAI or equivalent) for the underlying LLM"},
        {"code": "AGENT_MODEL_CONNECTED", "type": "NODE_CONNECTED", "sourceNodeType": "AI_AGENT", "targetNodeType": "CHAT_MODEL", "weight": 15, "orderIndex": 4, "description": "Connect the Chat Model into the AI Agent's model input"},
        {"code": "SYSTEM_PROMPT_SET", "type": "PARAMETER_CONFIGURED", "targetNodeType": "AI_AGENT", "parameterPath": "systemMessage", "expectedValue": "<non-empty, min length 10>", "weight": 15, "orderIndex": 5, "description": "Configure a system prompt on the AI Agent (≥10 characters)"},
        {"code": "FIRST_EXECUTION_SUCCESS", "type": "EXECUTION_SUCCESS", "weight": 20, "orderIndex": 6, "description": "Run the workflow — get at least one successful execution"},
    ],
    "hints": [
        # CHAT_TRIGGER_EXISTS
        {"requirementCode": "CHAT_TRIGGER_EXISTS", "level": 1, "content": "Your workflow needs an entry point for user messages. What kind of trigger listens for chat input?", "triggerAfterSeconds": 180},
        {"requirementCode": "CHAT_TRIGGER_EXISTS", "level": 2, "content": "Open the nodes panel and search for 'Chat Trigger' or 'Manual Trigger' as a starting point. For this lab, Chat Trigger is preferred."},
        {"requirementCode": "CHAT_TRIGGER_EXISTS", "level": 3, "content": "Drag a Chat Trigger node onto the canvas. You don't need to configure much — just ensure it exists and is enabled."},
        {"requirementCode": "CHAT_TRIGGER_EXISTS", "level": 4, "content": "Solution: Add a 'Chat Trigger' node (n8n-nodes-base.chatTrigger or manualTrigger) to the canvas. This satisfies the first requirement."},
        # AI_AGENT_EXISTS
        {"requirementCode": "AI_AGENT_EXISTS", "level": 1, "content": "The brain of your workflow is missing. What node type can reason and generate responses using an LLM?"},
        {"requirementCode": "AI_AGENT_EXISTS", "level": 2, "content": "Search the nodes panel for 'AI Agent'. It's the LangChain agent node that orchestrates tools and a chat model."},
        {"requirementCode": "AI_AGENT_EXISTS", "level": 3, "content": "Add the AI Agent node to the canvas, near your Chat Trigger. You'll connect a Chat Model to it next."},
        {"requirementCode": "AI_AGENT_EXISTS", "level": 4, "content": "Solution: Add an 'AI Agent' node. It should appear as a node with inputs for Chat Model, Tools, and Memory."},
        # CHAT_MODEL_EXISTS
        {"requirementCode": "CHAT_MODEL_EXISTS", "level": 1, "content": "Your AI Agent exists but can't think yet. What component actually calls the language model?"},
        {"requirementCode": "CHAT_MODEL_EXISTS", "level": 2, "content": "You need a Chat Model node — e.g., 'OpenAI Chat Model' or 'LM Chat OpenAI'. Check the AI section of the nodes panel."},
        {"requirementCode": "CHAT_MODEL_EXISTS", "level": 3, "content": "Add an OpenAI Chat Model node. In mock mode it's pre-configured; in live mode the lab pre-fills the AI Gateway URL and token for you."},
        {"requirementCode": "CHAT_MODEL_EXISTS", "level": 4, "content": "Solution: Add an 'OpenAI Chat Model' (or equivalent LM Chat) node to the canvas. Leave its credentials pointing at the AI Gateway."},
        # AGENT_MODEL_CONNECTED
        {"requirementCode": "AGENT_MODEL_CONNECTED", "level": 1, "content": "Your AI Agent exists, but something is missing before it can think. What component actually processes the user's message?"},
        {"requirementCode": "AGENT_MODEL_CONNECTED", "level": 2, "content": "Look closely at the AI Agent node's connections panel. See the 'Chat Model' input?"},
        {"requirementCode": "AGENT_MODEL_CONNECTED", "level": 3, "content": "Try dragging a connection from your Chat Model node's output into the AI Agent's 'Chat Model' input slot."},
        {"requirementCode": "AGENT_MODEL_CONNECTED", "level": 4, "content": "Solution: Add an OpenAI Chat Model (or equivalent) node and connect its output to the AI Agent node's 'Chat Model' input slot. Either drag Chat Model → AI Agent or vice versa — the requirement accepts both directions."},
        # SYSTEM_PROMPT_SET
        {"requirementCode": "SYSTEM_PROMPT_SET", "level": 1, "content": "Your agent has no personality yet. Where do you tell an AI agent who it is and how to behave?"},
        {"requirementCode": "SYSTEM_PROMPT_SET", "level": 2, "content": "Open the AI Agent node's settings and look for 'System Message' or 'Prompt' field."},
        {"requirementCode": "SYSTEM_PROMPT_SET", "level": 3, "content": "In the AI Agent configuration, set System Message to something like: 'You are a helpful assistant for new AI engineers. Be encouraging, concise, and explain your reasoning.' (minimum 10 characters)"},
        {"requirementCode": "SYSTEM_PROMPT_SET", "level": 4, "content": "Solution: Select the AI Agent node → set parameter 'systemMessage' (or options.systemMessage) to a non-empty value ≥10 chars, e.g., 'You are a helpful AI assistant that answers chat messages clearly.' Save the node."},
        # FIRST_EXECUTION_SUCCESS
        {"requirementCode": "FIRST_EXECUTION_SUCCESS", "level": 1, "content": "Everything looks wired up — have you actually *run* it yet? What happens when you click Execute?"},
        {"requirementCode": "FIRST_EXECUTION_SUCCESS", "level": 2, "content": "In n8n, click 'Execute Workflow' or 'Test Workflow' and send a message via the Chat Trigger's test panel (e.g., 'Hello!'). Watch the execution log."},
        {"requirementCode": "FIRST_EXECUTION_SUCCESS", "level": 3, "content": "If the execution failed, check the error tab: common issues are missing Chat Model connection or empty system prompt. Fix, then re-run."},
        {"requirementCode": "FIRST_EXECUTION_SUCCESS", "level": 4, "content": "Solution: With all nodes in place and system prompt set, click Execute Workflow → open the Chat modal and send 'Hello' → verify the execution shows SUCCESS (green). If using mock simulation, POST to /api/v1/test/environments/{id}/simulate with {\"action\":\"execution\",\"status\":\"SUCCESS\"}."},
    ],
    "skillWeights": {
        "PROMPT_ENGINEERING": 3,
        "AI_AGENTS": 5,
        "TOOL_CALLING": 1,
        "AUTOMATION": 2
    }
}

def seed_data(db: Session):
    # Ensure demo users
    from app.core.security import ensure_demo_users
    ensure_demo_users(db)

    existing = db.query(Lab).filter(Lab.code == LAB_001["code"]).first()
    if existing:
        print(f"LAB-001 already exists: {existing.id}")
        return existing

    lab = Lab(
        id=str(uuid.uuid4()),
        code=LAB_001["code"],
        title=LAB_001["title"],
        objective=LAB_001["objective"],
        description=LAB_001["description"],
        instructions=LAB_001["instructions"],
        prerequisites=LAB_001["prerequisites"],
        difficulty=LAB_001["difficulty"],
        duration_minutes=LAB_001["durationMinutes"],
        status=LAB_001["status"],
        max_hint_level=LAB_001["maxHintLevel"],
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(lab)
    db.flush()
    for req in LAB_001["requirements"]:
        r = LabRequirement(
            id=str(uuid.uuid4()),
            lab_id=lab.id,
            code=req["code"],
            type=req["type"],
            target_node_type=req.get("targetNodeType"),
            source_node_type=req.get("sourceNodeType"),
            parameter_path=req.get("parameterPath"),
            expected_value=req.get("expectedValue"),
            expected_pattern=req.get("expectedPattern"),
            weight=req["weight"],
            order_index=req["orderIndex"],
            description=req.get("description")
        )
        db.add(r)
    db.flush()
    # Map code to id for hints
    req_map = {r.code: r.id for r in db.query(LabRequirement).filter(LabRequirement.lab_id == lab.id).all()}
    for h in LAB_001["hints"]:
        db.add(LabHintDefinition(
            id=str(uuid.uuid4()),
            lab_requirement_id=req_map.get(h["requirementCode"]),
            level=h["level"],
            content=h["content"],
            trigger_after_seconds=h.get("triggerAfterSeconds")
        ))
    for tag, weight in LAB_001["skillWeights"].items():
        db.add(LabSkillWeight(lab_id=lab.id, skill_tag=tag, weight=weight))
    db.commit()
    print(f"Seeded LAB-001: {lab.id}")
    return lab
