import assert from 'node:assert/strict'
import { separarNivel } from './nivel.js'

assert.deepEqual(separarNivel('o preço romper a resistência de US$ 46.185', '45800'), { texto: 'o preço romper a resistência', nivel: '46.185', sentido: 'sobe' })
assert.equal(separarNivel('o preço perder o suporte de US$ 45.649.', '45800').sentido, 'desce')
assert.equal(separarNivel('o preço ficar entre US$ 45.000 e US$ 46.000', '45800').nivel, null)
assert.equal(separarNivel('o preço fizer uma nova máxima', '45800').texto, 'o preço fizer uma nova máxima')
assert.deepEqual(separarNivel('O preço superar a resistência de US$ 46.185 com volume.', '45800'), { texto: 'O preço superar a resistência com volume', nivel: '46.185', sentido: 'sobe' })
console.log('nivel ok')
