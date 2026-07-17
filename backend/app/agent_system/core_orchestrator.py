import os
from openai import OpenAI
from langgraph.graph import StateGraph, END
from app.agent_system.config import RZDOrchestratorState, GeneratedAgentConfig, AgentSystemSettings

#Инициализируем клиент для работы с локальным Qwen
client = OpenAI(
    base_url=os.getenv("QWEN_API_BASE", AgentSystemSettings.QWEN_API_BASE),
    api_key=os.getenv("QWEN_API_KEY", "mock-key-for-local-circuit")
)

#Узел классификации входящего запроса
def classify_request_node(state: RZDOrchestratorState):
    print(f"\n[Узел 1] Классификация запроса: '{state['original_request']}'")
    request_text = state["original_request"].lower()

    agent_triggers = ["создай", "сгенерируй", "спроектируй", "агент", "бот"]

    matches = [word for word in agent_triggers if word in request_text]

    if ("агент" in request_text or "бот" in request_text) and any(
            x in request_text for x in ["созда", "сгенер", "спроектир"]):
        category = "new_agent_request"
    elif len(matches) >= 2:
        category = "new_agent_request"
    else:
        category = "standard_task"

    print(f"-> Определена категория: {category}")
    return {"task_category": category}

#Узел Мета-Агента
def meta_agent_node(state: RZDOrchestratorState):
    print("[Узел 2] Мета-Агент проектирует ИИ-сотрудника через Qwen...")

    prompt = f"""Ты - Мета-Агент ГВЦ РЖД. Твоя задача - спроектировать 
    специализированного ИИ-агента под запрос пользователя.
    Запрос пользователя: "{state['original_request']}"

    Сгенерируй конфигурацию агента строго в соответствии со схемой JSON."""

    try:
        response = client.beta.chat.completions.parse(
            model=AgentSystemSettings.QWEN_MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            response_format=GeneratedAgentConfig,
            temperature=0.3
        )

        agent_config = response.choices[0].message.parsed
        agent_json = agent_config.model_dump_json(indent=2)

        return {"final_response": f"Успешно спроектирован новый агент!\nКонфигурация:\n{agent_json}"}

    except Exception as e:
        error_msg = f"Ошибка вызова локального Qwen: {str(e)}"
        print(f"!!! {error_msg}")
        return {
            "errors": state.get("errors", []) + [error_msg],
            "final_response": "Не удалось сгенерировать агента из-за ошибки связи с моделью."
        }

#Узел исполнения стандартных задач
def execution_node(state: RZDOrchestratorState):
    print("[Узел 3] Передача задачи в контур автоматизации сценариев РЖД...")
    return {
        "final_response": f"Запущена автоматическая обработка стандартной задачи: '{state['original_request']}'"
    }

#=====================================================
#Сборка графа LangGraph и настройка переходов

#Функция-маршутизатор (проверяет task_category в текущем состоянии)
def router_logic(state: RZDOrchestratorState):
    if state.get("task_category") == "new_agent_request":
        return "meta_agent"
    return "execution"


workflow = StateGraph(RZDOrchestratorState)

#Добавляем наши узлы
workflow.add_node("classifier", classify_request_node)
workflow.add_node("meta_agent", meta_agent_node)
workflow.add_node("execution", execution_node)

#Логика связей
workflow.set_entry_point("classifier")

workflow.add_conditional_edges(
    "classifier",
    router_logic,
    {
        "meta_agent": "meta_agent",
        "execution": "execution"
    }
)

workflow.add_edge("meta_agent", END)
workflow.add_edge("execution", END)

orchestrator_app = workflow.compile()


if __name__ == "__main__":
    print("=== ЗАПУСК ТЕСТИРОВАНИЯ ВНУТРЕННЕГО КОНТУРА ===")

    # Тест 1: Запрос на мета-агента
    test_1 = {"original_request": "Система, создай нового агента для того, чтобы подсчитать: если дата счета-фактуры превышает 30 дней, установи флаг для проверки и отправь уведомление в финансовый отдел", "errors": []}
    res1 = orchestrator_app.invoke(test_1)
    print(f"ИТОГ ТЕСТА 1:\n{res1['final_response']}\n")
    print("-" * 50)

    # Тест 2: Обычная задача
    test_2 = {"original_request": "000", "errors": []}
    res2 = orchestrator_app.invoke(test_2)
    print(f"ИТОГ ТЕСТА 2:\n{res2['final_response']}\n")