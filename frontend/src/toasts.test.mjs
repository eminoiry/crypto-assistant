import assert from 'node:assert/strict'
import { chave, classe, escolher } from './toasts.js'

const a = (id, nivel = 'informativo', tipo = 'x', lida = 0) => ({ id, nivel, tipo, lida, tempo_ms: id * 10, mensagem: 'm' })
assert.equal(classe(a(1, 'critico', 'erro_interno')), 'erro')
assert.equal(classe(a(1, 'critico', 'stop_loss')), 'critico')
assert.equal(classe(a(1, 'importante')), 'info')
// primeira resposta: nada do histórico, só erros ainda não lidos nem fechados
const hist = [a(4, 'critico', 'erro_interno', 1), a(3, 'critico', 'feed_sem_dados'), a(2, 'critico', 'erro_interno'), a(1)]
let r = escolher(hist, null, new Set([chave(hist[2])]))
assert.deepEqual(r.novos.map((x) => x.id), [3]); assert.equal(r.visto, 4)
// depois: só os novos, do mais antigo ao mais novo
r = escolher([a(6), a(5), ...hist], 4, new Set())
assert.deepEqual(r.novos.map((x) => x.id), [5, 6])
// lote grande: críticos e erros não se perdem
const lote = [a(1, 'critico', 'stop_loss'), a(2, 'critico', 'erro_interno'), ...[3, 4, 5, 6, 7, 8, 9].map((i) => a(i))]
assert.deepEqual(escolher(lote, 0, new Set()).novos.map((x) => x.id), [1, 2, 7, 8, 9])
console.log('toasts ok')
