import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Em desenvolvimento, as chamadas à API vão para o robô local (127.0.0.1:8000). Em produção, o FastAPI serve esta tela.
const api = 'http://127.0.0.1:8000'
const rotas = ['/estado', '/carteira', '/comandos', '/operacao', '/notificacoes', '/config', '/sugestao', '/health', '/velas', '/historico', '/curva', '/cenario']
export default defineConfig({
  plugins: [react()],
  server: { proxy: Object.fromEntries(rotas.map((r) => [r, api])) },
})
