# Настройка robin-converter в Cursor

1. Соберите сервер: `npm install && npm run build` в каталоге `smartlms/tools/mcp-robin-converter/`.
2. В `~/.cursor/mcp.json` в объект `mcpServers` добавьте:

```json
"robin-converter": {
  "command": "node",
  "args": ["<ABS_PATH>/smartlms/tools/mcp-robin-converter/dist/index.js"]
}
```

3. Перезапустите Cursor или обновите список MCP-серверов.
4. Проверка: в чате с включённым MCP вызовите инструмент `list_robin_variables` с путём к тестовому `.itrobot`.

Альтернатива: `npx tsx src/index.ts` из каталога пакета (после `npm install`), если не хотите собирать `dist/`.
