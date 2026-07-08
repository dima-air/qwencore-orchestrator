# mcp-robin-converter

Локальный MCP-сервер для Cursor: разбор Robin **`.itrobot`** и **`.rfs`**, генерация черновиков артефактов SmartLMS (реестр, UI, Python, Playwright).

## Сборка

```bash
cd smartlms/tools/mcp-robin-converter
npm install
npm run build
```

## Инструменты

| Tool | Назначение |
|------|------------|
| `parse_itrobot` | JSON: переменные, Main/ActionGuid, sharpcode, API, Excel COL*, report templates, **robot_type**, **browser_actions**, security_findings |
| `parse_rfs` | Дерево действий Robin Studio (.rfs): Web.*/Excel.*/Base.*, Properties, Exclude, Variables (GUID) |
| `robin_to_playwright` | Черновик Python (`playwright.async_api`) по `.rfs` или `.itrobot` |
| `generate_scenario_skeleton` | Фрагменты для `registry.py`, `scenario_ui.py`, шаблон модуля (в т. ч. **BrowserScenario** при browser/mixed), markdown |
| `list_robin_variables` | Только список свойств-переменных |
| `diff_robots` | Сравнение двух `.itrobot` |

## Подключение в Cursor

Фрагмент для `~/.cursor/mcp.json` (путь к `dist/index.js` замените при необходимости):

```json
"robin-converter": {
  "command": "node",
  "args": ["/absolute/path/to/smartlms/tools/mcp-robin-converter/dist/index.js"]
}
```

После изменений исходников выполняйте `npm run build`.

Подробнее: [MCP-CURSOR-SETUP.md](./MCP-CURSOR-SETUP.md).
