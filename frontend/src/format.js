// Os números chegam da API como TEXTO. Aqui só se formata para exibir: nenhuma conta com dinheiro no navegador.
const fmt = (d) => new Intl.NumberFormat('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d })
const cache = {}
const nf = (d) => (cache[d] ??= fmt(d))

export const numero = (s, d = 2) => (s == null ? '—' : nf(d).format(Number(s)))
export const comSinal = (s, d = 6) => {
  if (s == null) return '—'
  const v = Number(s)
  return (v > 0 ? '+' : v < 0 ? '−' : '') + nf(d).format(Math.abs(v))
}
export const sinalDe = (s) => (Number(s) > 0 ? 'ganho' : Number(s) < 0 ? 'perda' : 'neutro')
export const pct = (s, d = 2) => (s == null ? '—' : `${nf(d).format(Number(s) * 100)}%`)
// "1,5" (por cento, digitado) -> "0.015" (fração). toFixed evita ruído de ponto flutuante.
export const pctParaFracao = (txt) => {
  const v = Number(String(txt).replace(',', '.'))
  return Number.isFinite(v) ? (v / 100).toFixed(6).replace(/0+$/, '').replace(/\.$/, '') : ''
}
export const fracaoParaPct = (f) => (f == null ? '' : String(Number(f) * 100).replace('.', ','))
export const decimalTexto = (txt) => String(txt).trim().replace(',', '.')
export const hora = (ms) => (ms ? new Date(ms).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : '—')
export const dataHora = (ms) => (ms ? new Date(ms).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '—')
// Data, hora e fuso do computador, ex.: "21/12/2026, 13:00 GMT-3"
export const dataHoraFuso = (ms) => (ms ? new Date(ms).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'shortOffset' }) : '—')
export const pctSinal = (s, d = 2) => (s == null ? '—' : `${comSinal(s, d)}%`)
