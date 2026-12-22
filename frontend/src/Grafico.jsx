import { useEffect, useMemo, useRef, useState } from 'react'
import { get } from './api.js'
import { dataHoraFuso, numero } from './format.js'
import { afastar, marcasRedondas } from './eixo.js'

const INTERVALOS = ['1m', '5m', '15m', '1h', '4h', '1d']
const N = (s) => Number(s) // só para posicionar no desenho; nenhum valor em dinheiro é calculado aqui

// Velas minimalistas. Básico: só as velas. Avançado: intervalo, Bollinger, suportes/resistências e a grade do robô.
export default function Grafico({ avancado, grade, intervalo, aoMudarIntervalo }) {
  const iv = avancado ? intervalo : '15m'
  const [dados, setDados] = useState(null)
  const [erro, setErro] = useState(false)
  const [sobre, setSobre] = useState({ bollinger: false, nivelsr: false, grade: true })
  const [i, setI] = useState(null) // vela sob o ponteiro
  const caixa = useRef(null)
  const [larg, setLarg] = useState(640)
  const [altura, setAltura] = useState(340)

  useEffect(() => {
    let vivo = true
    const buscar = async () => {
      try { const d = await get(`/velas?intervalo=${iv}&limite=${avancado ? 120 : 96}`); if (vivo) { setDados(d); setErro(false) } }
      catch { if (vivo) setErro(true) }
    }
    setDados((d) => (d?.intervalo === iv ? d : null)); buscar()
    const t = setInterval(() => { if (!document.hidden) buscar() }, 10000)
    return () => { vivo = false; clearInterval(t) }
  }, [iv, avancado])

  useEffect(() => {
    const el = caixa.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => { setLarg(Math.max(280, Math.floor(e.contentRect.width))); setAltura(Math.floor(e.contentRect.height)) })
    ro.observe(el)
    return () => ro.disconnect()
  }, [dados === null])

  // No computador o card estica até a altura da coluna ao lado; no celular a altura é fixa.
  const alt = Math.min(760, Math.max(larg < 520 ? 260 : 340, altura))
  const MD = 64 // margem direita para os preços
  const g = useMemo(() => {
    if (!dados) return null
    const v = dados.velas
    let lo = Math.min(...v.map((x) => N(x.min))), hi = Math.max(...v.map((x) => N(x.max)))
    if (avancado && sobre.bollinger) for (const b of dados.bollinger) if (b) { lo = Math.min(lo, N(b.baixa)); hi = Math.max(hi, N(b.alta)) }
    const pad = (hi - lo) * 0.08 || 1
    lo -= pad; hi += pad
    const W = larg - MD, passo = W / v.length
    const y = (p) => 8 + (alt - 24) * (1 - (N(p) - lo) / (hi - lo))
    const marcas = marcasRedondas(lo, hi)
    return { v, lo, hi, W, passo, y, marcas }
  }, [dados, larg, alt, sobre.bollinger, avancado])

  const ultima = dados?.velas.at(-1)
  const sel = i != null && dados ? dados.velas[i] : null

  function mover(e) {
    if (!g) return
    const r = e.currentTarget.getBoundingClientRect()
    const k = Math.floor((e.clientX - r.left) / g.passo)
    setI(k >= 0 && k < g.v.length ? k : null)
  }

  // Linhas ficam atrás das velas; os rótulos vão por cima, todos à esquerda. As ordens são só traços, sem texto.
  const linhas = []
  if (g && avancado) {
    const junta = (p, rotulo, cls) => { if (p != null && N(p) >= g.lo && N(p) <= g.hi) linhas.push({ p, rotulo, cls, y: g.y(p) }) }
    if (sobre.nivelsr) {
      dados.resistencias.forEach((p) => junta(p, 'Resistência', 'res'))
      dados.suportes.forEach((p) => junta(p, 'Suporte', 'sup'))
    }
    if (grade && sobre.grade) {
      junta(grade.p0, 'Início', 'ref'); junta(grade.sl, 'Stop-Loss', 'sl'); junta(grade.sg, 'Stop-Gain', 'sg')
      grade.niveis.forEach((n) => junta(n.preco, null, 'ordem'))
    }
  }
  const rotulos = afastar(linhas.filter((l) => l.rotulo), 14, 14)
  const yUltimo = g && ultima ? g.y(ultima.f) : null

  return (
    <section className="grafico" aria-label="Gráfico do Bitcoin">
      <div className="grafico-topo">
        <div>
          <h2 className="rotulo-h">Bitcoin</h2>
          <div className="preco" aria-live="off">{ultima ? numero(ultima.f, 2) : '—'}<span className="un"> USDT</span></div>
        </div>
        {avancado ? (
          <>
            <div role="radiogroup" aria-label="Intervalo das velas" className="seg">
              {INTERVALOS.map((x) => (
                <button key={x} role="radio" aria-checked={iv === x} onClick={() => aoMudarIntervalo(x)}>{x}</button>
              ))}
            </div>
            <div className="fichas" role="group" aria-label="Camadas do gráfico">
              <button className="ficha" aria-pressed={sobre.bollinger} onClick={() => setSobre({ ...sobre, bollinger: !sobre.bollinger })}>Bollinger</button>
              <button className="ficha" aria-pressed={sobre.nivelsr} onClick={() => setSobre({ ...sobre, nivelsr: !sobre.nivelsr })}>Suportes e resistências</button>
              {grade && <button className="ficha" aria-pressed={sobre.grade} onClick={() => setSobre({ ...sobre, grade: !sobre.grade })}>Minha grade</button>}
            </div>
          </>
        ) : <span className="rotulo">Últimas 24 horas</span>}
      </div>

      <div className="grafico-area" ref={caixa} style={{ minHeight: larg < 520 ? 260 : 340 }}>
        {erro && !dados && <p className="vazio" role="status">Gráfico indisponível agora. O robô continua funcionando.</p>}
        {!dados && !erro && <div className="carregando" style={{ height: '100%' }} aria-label="Carregando gráfico" />}
        {g && (
          <svg key={iv} className="velas" width={larg} height={alt} role="img" tabIndex={0}
            aria-label={`Velas de ${iv} do Bitcoin. Último preço ${numero(ultima.f, 2)} USDT. Mínima ${numero(Math.min(...g.v.map((x) => N(x.min))), 0)}, máxima ${numero(Math.max(...g.v.map((x) => N(x.max))), 0)}.`}
            onPointerMove={mover} onPointerLeave={() => setI(null)}>
            {g.marcas.map((p) => (
              <g key={p} className="grade-h">
                <line x1="0" x2={g.W} y1={g.y(p)} y2={g.y(p)} />
                {Math.abs(g.y(p) - yUltimo) >= 18 && <text x={g.W + MD / 2} y={g.y(p) + 4} textAnchor="middle">{numero(p, 0)}</text>}
              </g>
            ))}

            {avancado && sobre.bollinger && (() => {
              const pts = (k) => dados.bollinger.map((b, j) => (b ? `${(j + 0.5) * g.passo},${g.y(b[k])}` : null)).filter(Boolean)
              const alta = pts('alta'), baixa = pts('baixa')
              return (
                <g className="sobre-entra">
                  <polygon className="banda" points={[...alta, ...baixa.slice().reverse()].join(' ')} />
                  <polyline className="b-ext" points={alta.join(' ')} /><polyline className="b-ext" points={baixa.join(' ')} />
                  <polyline className="b-meio" points={pts('meio').join(' ')} />
                </g>
              )
            })()}

            <g className="sobre-entra">
              {linhas.map((l) => <line key={`${l.cls}-${l.p}`} className={`lin ${l.cls}`} x1="0" x2={g.W} y1={l.y} y2={l.y} />)}
            </g>
            <line className="ultimo-linha" x1="0" x2={g.W} y1="0" y2="0" style={{ transform: `translateY(${yUltimo}px)` }} />

            {g.v.map((x, j) => {
              const cx = (j + 0.5) * g.passo, alta = N(x.f) >= N(x.a), larguraC = Math.max(1.5, Math.min(12, g.passo * 0.62))
              const topo = g.y(Math.max(N(x.a), N(x.f))), base = g.y(Math.min(N(x.a), N(x.f)))
              return (
                <g key={x.t} className={`vela ${alta ? 'alta' : 'baixa'}`}>
                  <line x1={cx} x2={cx} y1={g.y(x.max)} y2={g.y(x.min)} />
                  <rect x={cx - larguraC / 2} y={topo} width={larguraC} height={Math.max(1, base - topo)} rx="1" />
                </g>
              )
            })}

            {rotulos.map((l) => <text key={`${l.cls}-${l.p}`} className={`lin-rotulo ${l.cls}`} x="4" y={l.y - 4}>{l.rotulo} {numero(l.p, 0)}</text>)}

            <g className="ultimo" style={{ transform: `translateY(${yUltimo}px)` }}>
              <rect x={g.W + 2} y="-10" width={MD - 4} height="20" rx="6" />
              <text x={g.W + MD / 2} y="4" textAnchor="middle">{numero(ultima.f, 0)}</text>
            </g>

            {sel && (
              <g className="cruz" pointerEvents="none">
                <line x1={(i + 0.5) * g.passo} x2={(i + 0.5) * g.passo} y1="0" y2={alt} />
              </g>
            )}
          </svg>
        )}
        {sel && (
          <div className="dica" style={{ left: (i + 0.5) * g.passo, translate: `${-100 * (i + 0.5) * g.passo / (larg - MD)}%` }} role="status">
            <b>{dataHoraFuso(sel.t)}</b>
            <dl>
              <dt>Abertura</dt><dd>{numero(sel.a, 2)}</dd><dt>Máxima</dt><dd>{numero(sel.max, 2)}</dd>
              <dt>Mínima</dt><dd>{numero(sel.min, 2)}</dd><dt>Fechamento</dt><dd>{numero(sel.f, 2)}</dd>
            </dl>
          </div>
        )}
      </div>
    </section>
  )
}
