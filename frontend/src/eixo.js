// Contas só de desenho (posição na tela), nunca de dinheiro.

/** Preços redondos (1, 2 ou 5 × 10ⁿ, mínimo 1) dentro da faixa: de 3 a 5 linhas. */
export function marcasRedondas(lo, hi) {
  const bruto = (hi - lo) / 4
  const base = 10 ** Math.floor(Math.log10(bruto))
  const passo = Math.max(1, base * [1, 2, 5, 10].find((m) => m * base >= bruto))
  const marcas = []
  for (let p = Math.ceil(lo / passo) * passo; p < hi; p += passo) marcas.push(p)
  return marcas
}

/** Separa rótulos empilhados: ordena por y e mantém ao menos `min` px entre eles, a partir de `topo`. */
export function afastar(itens, min, topo) {
  let piso = topo
  return [...itens].sort((a, b) => a.y - b.y).map((l) => {
    const y = Math.max(l.y, piso)
    piso = y + min
    return { ...l, y }
  })
}
