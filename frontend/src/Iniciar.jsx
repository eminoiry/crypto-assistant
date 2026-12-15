import { useEffect, useState } from 'react'
import { get, enviarComando, errosPorCampo } from './api.js'
import { Dialogo } from './ui.jsx'
import { decimalTexto, fracaoParaPct, pctParaFracao } from './format.js'

export default function Iniciar({ aberto, aoFechar, estrategias, aoConcluir }) {
  const [f, setF] = useState({ estrategia: 'conservador', qtd: '', usdt: '', espaco: '1' })
  const [erros, setErros] = useState({})
  const [enviando, setEnviando] = useState(false)
  const [editouUsdt, setEditouUsdt] = useState(false)

  // Valores sugeridos ao abrir (a moeda e o USDT continuam editáveis).
  useEffect(() => {
    if (!aberto) return
    setErros({}); setEditouUsdt(false)
    get('/sugestao').then((s) => setF((x) => ({ ...x, qtd: s.qtd.replace('.', ','), usdt: s.usdt_reservado ?? '', espaco: fracaoParaPct(s.espaco) })))
  }, [aberto])

  const mudarQtd = (v) => {
    setF((x) => ({ ...x, qtd: v }))
    const n = decimalTexto(v)
    if (!editouUsdt && Number(n) > 0) get(`/sugestao?qtd=${encodeURIComponent(n)}`).then((s) => setF((x) => ({ ...x, usdt: s.usdt_reservado ?? x.usdt }))).catch(() => {})
  }

  async function enviar(e) {
    e.preventDefault()
    setEnviando(true); setErros({})
    const corpo = { estrategia: f.estrategia, qtd: decimalTexto(f.qtd), usdt_reservado: decimalTexto(f.usdt), espaco: pctParaFracao(f.espaco) }
    const r = await enviarComando('iniciar', { url: '/operacao/iniciar', corpo })
    setEnviando(false)
    if (r.status === 422) { setErros(errosPorCampo(r.dados)); return }
    if (!r.ok) { setErros({ _geral: r.resultado }); return }
    aoConcluir('Operação iniciada em simulação.')
  }

  const campo = (id, rotulo, ajuda, extra) => (
    <div className="campo">
      <label htmlFor={id}>{rotulo}</label>
      <input id={id} inputMode="decimal" autoComplete="off" value={f[extra.chave]} aria-invalid={!!erros[extra.erro]} aria-describedby={`${id}-a`}
        onChange={(e) => (extra.aoMudar ? extra.aoMudar(e.target.value) : setF({ ...f, [extra.chave]: e.target.value }))} />
      <div id={`${id}-a`} className={erros[extra.erro] ? 'erro' : 'ajuda'}>{erros[extra.erro] ?? ajuda}</div>
    </div>
  )

  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="Iniciar operação">
      <form onSubmit={enviar} style={{ display: 'grid', gap: '1rem' }} noValidate>
        <p className="aviso-faixa">Modo simulação: nenhum dinheiro real é usado.</p>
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
          {campo('usdt', 'USDT reservado para compras', 'Sugerido: BTC × preço atual. Você pode mudar.', { chave: 'usdt', erro: 'usdt_reservado', aoMudar: (v) => { setEditouUsdt(true); setF((x) => ({ ...x, usdt: v })) } })}
        </div>
        {campo('espaco', 'Espaçamento da grade (%)', 'Distância entre uma ordem e outra. Padrão: 1%.', { chave: 'espaco', erro: 'espaco' })}
        {erros._geral && <div className="aviso-faixa mau" role="alert">{erros._geral}</div>}
        <div className="linha-btn">
          <button type="submit" className="btn primario" disabled={enviando}>{enviando ? 'Iniciando…' : 'Iniciar em simulação'}</button>
          <button type="button" className="btn" onClick={aoFechar}>Cancelar</button>
        </div>
      </form>
    </Dialogo>
  )
}
