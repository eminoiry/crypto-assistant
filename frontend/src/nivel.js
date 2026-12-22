// Separa o preço que encerra a condição ("... a resistência de US$ 46.185"), para a tela destacar.
// Só quando há um único valor (pode vir um complemento curto depois); senão o texto da IA fica como veio.
export function separarNivel(se, preco) {
  const m = se.match(/^(.*?)(?:\s+(?:de|em))?\s+US\$\s?(\d{1,3}(?:\.\d{3})*(?:,\d+)?)(\s+[^\d$.]{1,40})?\.?$/)
  if (!m || m[1].includes('US$')) return { texto: se, nivel: null, sentido: null }
  const valor = Number(m[2].replaceAll('.', '').replace(',', '.'))
  return { texto: m[1] + (m[3] ?? ''), nivel: m[2], sentido: preco ? (valor >= Number(preco) ? 'sobe' : 'desce') : null }
}
