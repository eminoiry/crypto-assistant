import { useEffect, useRef, useState } from 'react'
import { get, enviarComando, errosPorCampo } from './api.js'
import { Dialogo } from './ui.jsx'
import { decimalTexto, fracaoParaPct, numero, pctParaFracao } from './format.js'

export default function Iniciar({ testnet, aberto, aoFechar, estrategias, aoConcluir }) {
  const [f, setF] = useState({ estrategia: 'conservador', qtd: '', usdt: '', espaco: null })   // null = o padrão da estratégia escolhida
  const [sug, setSug] = useState({ espaco: '0.01', espaco_spqvj: '0.05' })
  const [erros, setErros] = useState({})
  const [enviando, setEnviando] = useState(false)
  const digitado = useRef({})   // ref: a sugestão que chega atrasada não pode apagar o que foi digitado

  // Valores sugeridos ao abrir (a moeda e o USDT continuam editáveis).
  useEffect(() => {
    if (!aberto) return
    setErros({}); digitado.current = {}
    setF((x) => ({ ...x, espaco: null }))
    get('/sugestao').then((s) => { setSug(s); setF((x) => {
      const d = digitado.current
      return { ...x, qtd: d.qtd ? x.qtd : s.qtd.replace('.', ','), usdt: d.qtd || d.usdt ? x.usdt : s.usdt_reservado ?? '' }
    }) })
  }, [aberto])

  const padrao = fracaoParaPct(f.estrategia === 'spqvj' ? sug.espaco_spqvj : sug.espaco)
  const espaco = f.espaco ?? padrao

  const [aporte, setAporte] = useState(null)
  useEffect(() => {
    const q = decimalTexto(f.qtd), u = decimalTexto(f.usdt)
    if (!aberto || !(Number(q) > 0)) { setAporte(null); return }
    let vale = true
    get(`/sugestao?qtd=${encodeURIComponent(q)}${Number(u) > 0 ? `&usdt_pedido=${encodeURIComponent(u)}` : ''}`)
      .then((s) => { if (vale) setAporte(s.aporte) }).catch(() => {})
    return () => { vale = false }
  }, [aberto, f.qtd, f.usdt])
  const entra = [[aporte?.btc, 'BTC', 8], [aporte?.usdt, 'USDT', 2]].filter(([v]) => v).map(([v, m, casas]) => `${numero(v, casas)} ${m}`)

  const mudarQtd = (v) => {
    digitado.current.qtd = true
    setF((x) => ({ ...x, qtd: v }))
    const n = decimalTexto(v)
    if (!digitado.current.usdt && Number(n) > 0) get(`/sugestao?qtd=${encodeURIComponent(n)}`).then((s) => { if (!digitado.current.usdt) setF((x) => ({ ...x, usdt: s.usdt_reservado ?? x.usdt })) }).catch(() => {})
  }

  async function enviar(e) {
    e.preventDefault()
    setEnviando(true); setErros({})
    const corpo = { estrategia: f.estrategia, qtd: decimalTexto(f.qtd), usdt_reservado: decimalTexto(f.usdt), espaco: pctParaFracao(espaco) }
    const r = await enviarComando('iniciar', { url: '/operacao/iniciar', corpo })
    setEnviando(false)
    if (r.status === 422) { setErros(errosPorCampo(r.dados)); return }
    if (!r.ok) { setErros({ _geral: r.resultado }); return }
    aoConcluir(testnet ? 'Operação iniciada na Testnet.' : 'Operação iniciada em simulação.')
  }

  const campo = (id, rotulo, ajuda, extra) => (
    <div className="campo">
      <label htmlFor={id}>{rotulo}</label>
      <input id={id} inputMode="decimal" autoComplete="off" value={extra.valor ?? f[extra.chave]} aria-invalid={!!erros[extra.erro]} aria-describedby={`${id}-a`}
        onChange={(e) => { digitado.current[extra.chave] = true; if (extra.aoMudar) extra.aoMudar(e.target.value); else setF({ ...f, [extra.chave]: e.target.value }) }} />
      <div id={`${id}-a`} className={erros[extra.erro] ? 'erro' : 'ajuda'}>{erros[extra.erro] ?? ajuda}</div>
    </div>
  )

  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="Iniciar operação">
      <form onSubmit={enviar} style={{ display: 'grid', gap: '1rem' }} noValidate>
        <p className="aviso-faixa">{testnet ? 'Testnet da Binance: ordens de verdade com dinheiro fictício.' : 'Modo simulação: nenhum dinheiro real é usado.'}</p>
        <fieldset className="estrategias">
          <legend className="rotulo">Estratégia</legend>
          {estrategias.map((s) => (
            <label key={s.id} className="opcao">
              <input type="radio" name="estrategia" value={s.id} checked={f.estrategia === s.id} onChange={() => setF({ ...f, estrategia: s.id })} />
              <b>{s.nome}</b><span>{s.resumo}</span>
            </label>
          ))}
        </fieldset>
        {erros.estrategia && <div className="erro">{erros.estrategia}</div>}
        <div className="campos">
          {campo('qtd', 'Quanto de BTC usar', 'A parte do seu BTC que o robô pode vender e recomprar.', { chave: 'qtd', erro: 'qtd', aoMudar: mudarQtd })}
          {campo('usdt', 'USDT reservado para compras', 'Sugerido: BTC × preço atual. Você pode mudar.', { chave: 'usdt', erro: 'usdt_reservado', aoMudar: (v) => { setF((x) => ({ ...x, usdt: v })) } })}
        </div>
        {campo('espaco', 'Espaçamento da grade (%)', `Distância entre uma ordem e outra. Padrão: ${padrao}%.${f.estrategia === 'spqvj' ? ' Se virar Conservador, continua com este espaçamento.' : ''}`, { chave: 'espaco', erro: 'espaco', valor: espaco })}
        {entra.length > 0 && <p className="aviso-faixa" role="status">Aporte: o robô vai pegar mais {entra.join(' e ')} da sua conta. Entra como capital, não como lucro.</p>}
        {erros._geral && <div className="aviso-faixa mau" role="alert">{erros._geral}</div>}
        <div className="linha-btn">
          <button type="submit" className="btn primario" disabled={enviando}>{enviando ? 'Iniciando…' : testnet ? 'Iniciar na Testnet' : 'Iniciar em simulação'}</button>
          <button type="button" className="btn" onClick={aoFechar}>Cancelar</button>
        </div>
      </form>
    </Dialogo>
  )
}
