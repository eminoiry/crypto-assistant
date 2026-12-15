# Interface (React 19 + Vite)

JavaScript simples, sem biblioteca de gráfico. A API serve `frontend/dist` na mesma origem.

```bash
npm install
npx vite build      # gera dist/ (a API passa a servir a tela)
npm run dev         # desenvolvimento; as rotas da API passam pelo proxy para 127.0.0.1:8000
```

O navegador nunca faz conta com dinheiro: todo número chega da API em texto; aqui só se formata (pt-BR).
Regras visuais em `../DESIGN.md`.
