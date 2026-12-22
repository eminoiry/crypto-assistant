import assert from 'node:assert/strict'
import { afastar, marcasRedondas } from './eixo.js'

assert.deepEqual(marcasRedondas(44790, 45170), [44800, 44900, 45000, 45100])
assert.ok(marcasRedondas(45000.2, 45003.1).length >= 2)
assert.deepEqual(afastar([{ y: 20 }, { y: 2 }, { y: 22 }], 14, 14).map((l) => l.y), [14, 28, 42])
console.log('eixo ok')
