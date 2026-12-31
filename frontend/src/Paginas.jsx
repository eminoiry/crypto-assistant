import { separarNivel } from './nivel.js'
import { Fragment, useEffect, useRef, useState } from 'react'
import { get, post } from './api.js'
import { comSinal, dataHora, hora, numero, pctSinal, sinalDe } from './format.js'
import { IcAlerta, useConsulta } from './ui.jsx'

export const NOME_ESTADO = { OPERANDO: 'Operando', PAUSADO_SL: 'Parado pelo Stop-Loss', ENCERRADO_SG: 'Meta atingida', PARADO: 'Parado' }
const NOME_OPCAO = {
  manter: ['Manter a moeda', 'Fica como está e espera o mercado.'],
  vender: ['Vender tudo e ficar em USDT', 'Realiza o resultado agora.'],
  recomprar_mercado: ['Recomprar agora', 'Compra a moeda ao preço de mercado.'],
  recomprar_limite: ['Recomprar mais barato', 'Deixa uma ordem esperando. Pode não executar.'],
  reiniciar: ['Reiniciar a grade aqui', 'Começa uma nova operação com o preço atual.'],
}

// Resultado: o número principal é o ganho em moeda. O resto só aparece se ajudar a decidir.
export function Resumo({ e, avancado }) {
  const op = e.carteira.operacao, moeda = e.carteira.moeda_principal, lucro = op.ganho_em_moeda.total
  const m = e.carteira.moedas.find((x) => x.moeda === moeda), tot = e.carteira.total_referencia
  return (
    <section className="cartao resumo" aria-labelledby="h-res">
      <header>
        <h2 id="h-res" className="rotulo-h">Saldo total</h2>
        <span className="pilula">{op.pausado ? 'Pausado' : (NOME_ESTADO[op.estado] ?? op.estado)}</span>
      </header>
      <div className="grande">{numero(m ? m.total : op.moeda_do_robo, 6)}<span className="un">{moeda}</span></div>
      <p className={`lucro-total ${sinalDe(lucro)}`}>{comSinal(lucro, 6)} {moeda}<span className="suave"> lucro total</span></p>
      <dl className="lucro-partes" aria-label="De onde vem o lucro">
        <div><dt>Lucro da grade</dt><dd className={sinalDe(op.lucro_grade)}>{comSinal(op.lucro_grade, 6)} {moeda}</dd></div>
        <div><dt>PnL flutuante</dt><dd className={sinalDe(op.pnl_flutuante)}>{comSinal(op.pnl_flutuante, 6)} {moeda}</dd></div>
        {Number(op.ganho_anteriores) !== 0 && <div><dt>Operações anteriores</dt><dd className={sinalDe(op.ganho_anteriores)}>{comSinal(op.ganho_anteriores, 6)} {moeda}</dd></div>}
      </dl>
      <dl className="chave-valor">
        <dt>Disponível</dt><dd>{numero(m?.livre ?? 0, 6)} {moeda}</dd>
        <dt>Em ordens</dt><dd>{numero(m?.em_ordens ?? 0, 6)} {moeda}</dd>
        <dt>Ciclos concluídos</dt><dd>{op.ciclos.operacao_atual}</dd>
        {avancado && <>
          <dt>Estratégia</dt><dd className="cap">{op.estrategia}</dd>
          <dt>Variação da moeda</dt><dd>{comSinal(op.variacao_moeda.valor, 6)} {moeda}</dd>
        </>}
      </dl>
      {tot && <dl className="chave-valor estimativa">
        <dt>Estimativa em USDT</dt><dd>≈ {numero(tot.usdt, 2)}</dd>
        {tot.brl && <><dt>Estimativa em R$</dt><dd>≈ {numero(tot.brl, 2)}</dd></>}
      </dl>}
    </section>
  )
}

export function SemOperacao({ aoIniciar, testnet }) {
  return (
    <section className="cartao" aria-labelledby="h-sem">
      <h2 id="h-sem">Nenhuma operação em andamento</h2>
      <p className="suave">Escolha a estratégia e quanto do seu Bitcoin o robô pode usar. {testnet ? 'Tudo com dinheiro fictício, na Testnet.' : 'Tudo em simulação.'}</p>
      <div className="linha-btn"><button className="btn primario" onClick={aoIniciar}>Iniciar operação</button></div>
    </section>
  )
}

export function Carteira({ e, avancado }) {
  const c = e.carteira, tot = c.total_referencia
  const moedas = c.moedas.length ? c.moedas : Object.entries(e.config.carteira_paper).map(([moeda, total]) => ({ moeda, livre: total, em_ordens: '0' }))
  return (
    <div className="pagina-estreita">
      <section className="cartao" aria-labelledby="h-cart">
        <header><h2 id="h-cart">Sua carteira</h2><span className="rotulo">{e.config.modo === 'testnet' ? 'Testnet' : 'Simulação'}</span></header>
        <table className="tabela" aria-labelledby="h-cart">
          <thead><tr><th scope="col">Moeda</th><th scope="col">Livre</th><th scope="col">Em ordens</th></tr></thead>
          <tbody>{moedas.map((m) => (
            <tr key={m.moeda}><th scope="row">{m.moeda}</th><td>{numero(m.livre, m.moeda === 'BTC' ? 6 : 2)}</td><td>{numero(m.em_ordens, m.moeda === 'BTC' ? 6 : 2)}</td></tr>
          ))}</tbody>
        </table>
        {tot && <p className="referencia"><span className="tag-ref">referência</span><span>≈ {numero(tot.usdt, 2)} USDT</span>{tot.brl && <span>≈ R$ {numero(tot.brl, 2)}{c.brl_velha ? ' (cotação antiga)' : ''}</span>}</p>}
      </section>
      {avancado && c.operacao && (
        <section className="cartao" aria-labelledby="h-taxas">
          <h2 id="h-taxas">Taxas pagas</h2>
          <p className="grande-medio">{numero(c.operacao.taxas.equivalente.usdt, 2)}<span className="un"> USDT</span></p>
          <p className="ajuda">Soma das taxas de todas as operações, em valor de referência. Descontadas do ganho mostrado no início.</p>
        </section>
      )}
    </div>
  )
}

export function Avisos({ avisos, aoLer, aoLerTodos }) {
  const lista = avisos ?? []
  const [marcando, setMarcando] = useState(false)
  const titulo = useRef(null)
  async function lerTodos() {
    setMarcando(true)
    // o botão some depois: o foco vai para o título, não se perde
    if (await aoLerTodos(Math.max(...lista.map((a) => a.id)))) titulo.current?.focus()
    setMarcando(false)
  }
  return (
    <div className="pagina-estreita">
      <section className="cartao" aria-labelledby="h-av">
        <header>
          <h2 id="h-av" ref={titulo} tabIndex={-1}>Avisos</h2>
          {lista.some((a) => !a.lida) && <button className="btn" disabled={marcando} onClick={lerTodos}>{marcando ? 'Marcando…' : 'Marcar todos como lidos'}</button>}
        </header>
        {lista.length === 0 ? <p className="vazio">Nada por aqui ainda. Os avisos do robô aparecem nesta lista.</p> : (
          <ul className="lista">{lista.map((a) => (
            <li key={a.id} className={`item nivel-${a.nivel} ${a.lida ? 'lida' : ''}`}>
              <div className="meta"><span className="forte">{a.nivel === 'critico' ? 'Crítico' : a.nivel === 'importante' ? 'Importante' : 'Informativo'}</span><span className="suave">{hora(a.tempo_ms)}</span></div>
              <div>{a.mensagem}</div>
              {!a.lida && <div><button className="btn" onClick={() => aoLer(a.id)}>Marcar como lido</button></div>}
            </li>
          ))}</ul>
        )}
      </section>
    </div>
  )
}

// Ordem de compra fora da grade, esperando no mercado (no Início e na Grade). Os valores vêm prontos do backend.
export function Recompra({ g, aoCancelar }) {
  const r = g?.recompra_limite
  if (!r) return null
  return (
    <section className="aviso-faixa recompra" aria-labelledby="h-rec">
      <div>
        <h2 id="h-rec">Recompra esperando no mercado</h2>
        <p className="grande-medio">{numero(r.valor, 2)}<span className="un"> USDT</span></p>
        <p>Compra {numero(r.quantidade, 6)} BTC quando o preço chegar a {numero(r.preco, 2)}.</p>
      </div>
      <button className="btn" onClick={aoCancelar}>Cancelar recompra</button>
    </section>
  )
}

export function Grade({ e, aoCancelarRecompra }) {
  const g = e.grade
  if (!g) return <div className="pagina-estreita"><section className="cartao"><h2>Grade</h2><p className="vazio">Sem operação em andamento. A grade aparece quando você iniciar uma.</p></section></div>
  return (
    <div className="pagina-estreita">
      <section className="cartao" aria-labelledby="h-gr">
        <h2 id="h-gr">Marcos da operação</h2>
        <dl className="metricas">
          <div><dt>Preço de início</dt><dd>{numero(g.p0, 2)}</dd></div>
          <div><dt>Stop-Loss</dt><dd>{g.barra ? numero(g.sl, 2) : 'Sem'}</dd></div>
          <div><dt>Stop-Gain</dt><dd>{g.barra ? numero(g.sg, 2) : 'Sem'}</dd></div>
          <div><dt>Espaçamento</dt><dd>{numero(Number(g.espaco) * 100, 2)}%</dd></div>
        </dl>
      </section>
      <section className="cartao" aria-labelledby="h-ord">
        <h2 id="h-ord">Ordens da grade</h2>
        {g.niveis.length === 0 ? <p className="vazio">Sem ordens abertas agora.</p> : <table className="tabela" aria-labelledby="h-ord">
          <thead><tr><th scope="col">Lado</th><th scope="col">Preço</th><th scope="col">Quantidade</th><th scope="col">Situação</th></tr></thead>
          <tbody>{g.niveis.map((n) => (
            <tr key={n.degrau}><th scope="row">{n.lado === 'BUY' ? 'Compra' : 'Venda'}</th><td>{numero(n.preco, 2)}</td><td>{numero(n.quantidade, 6)}</td><td>{n.pendente ? 'Pendente' : 'Aberta'}</td></tr>
          ))}</tbody>
        </table>}
        <Recompra g={g} aoCancelar={aoCancelarRecompra} />
      </section>
    </div>
  )
}

const AUTOR = { gemini: 'Google Gemini', regras: 'regras sobre o gráfico' }
const NOME_ESTRATEGIA = { conservador: 'Conservador', agressivo: 'Agressivo', spqvj: 'SPQVJ' }
const quemEscreveu = (r) => `Gerado em ${dataHora(r.gerado_ms)} por ${AUTOR[r.autor] ?? r.autor}.`

const Manchetes = ({ itens }) => (
  <ul className="filas">{itens.map((n) => (
    <li key={n.link}><a className="manchete" href={n.link} target="_blank" rel="noreferrer"><span>{n.titulo}</span><span className="ajuda">{dataHora(n.tempo_ms)}</span></a></li>
  ))}</ul>
)

// Resumo de 3 linhas no Início. O relatório completo fica em Cenário (modo Avançado).
export function ResumoCenario() {
  const { dados } = useConsulta('/cenario', 30000)
  const r = dados?.relatorio
  return (
    <section className="cartao" aria-labelledby="h-rc">
      <h2 id="h-rc">Cenário do dia</h2>
      {!r ? <p className="vazio">O primeiro relatório aparece em instantes.</p> : <>
        <div className="linhas">{r.resumo.map((l, i) => <p key={i}>{l}</p>)}</div>
        <p className="ajuda">{quemEscreveu(r)} Não é recomendação de investimento.</p>
      </>}
    </section>
  )
}

// Eventos de alto impacto dos EUA; a hora é sempre a de Brasília.
const horaBrasilia = (ms) => new Date(ms).toLocaleString('pt-BR', { timeZone: 'America/Sao_Paulo', weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })

function Agenda({ eventos, fonte }) {
  // eventos no mesmo horário aparecem sob um único horário
  const horarios = new Map()
  for (const e of eventos) if (e.tempo_ms > Date.now()) horarios.set(e.tempo_ms, [...(horarios.get(e.tempo_ms) ?? []), e])
  return (
    <section className="cartao" aria-labelledby="h-ag">
      <h2 id="h-ag">Próximos eventos nos EUA</h2>
      {horarios.size === 0 ? <p className="vazio">Nenhum evento de alto impacto nas próximas 48 horas.</p> : <>
        <p className="alerta"><IcAlerta />O preço pode oscilar forte nestes horários.</p>
        <ul className="filas">{[...horarios].map(([quando, lista]) => (
          <li key={quando}>
            <b>{horaBrasilia(quando)}</b>
            {lista.map((e) => <div key={e.titulo}>{e.explicacao ?? e.titulo}{e.explicacao && <div className="ajuda" lang="en">{e.titulo}</div>}</div>)}
          </li>
        ))}</ul>
      </>}
      <p className="ajuda">Horário de Brasília. {fonte === 'lista fixa' ? 'A fonte está fora do ar: a lista fixa só traz as decisões de juros do Fed.' : `Fonte: ${fonte}.`}</p>
    </section>
  )
}

const semQuebra = (t) => t.replaceAll('US$ ', 'US$\u00a0') // o valor não se separa da moeda
const VIES = { alta: 'Tendência de alta', baixa: 'Tendência de queda', lateral: 'Mercado de lado' }

// Uma condição: a direção em ícone, o preço em destaque e o que pode acontecer.
function Cenarinho({ c, preco }) {
  const { texto, nivel, sentido } = separarNivel(c.se, preco)
  return (
    <li className={`condicao ${sentido ?? ''}`}>
      <svg viewBox="0 0 24 24" aria-hidden="true">{sentido === 'sobe' ? <path d="M12 19V5M6 11l6-6 6 6" /> : sentido === 'desce' ? <path d="M12 5v14M6 13l6 6 6-6" /> : <path d="M5 12h14M13 6l6 6-6 6" />}</svg>
      <b>Se {semQuebra(texto.replace(/^(O|A) /, (a) => a.toLowerCase()))}</b>
      {nivel && <span className="nivel"><span className="ajuda">US$</span> {nivel}</span>}
      <p className="suave">{semQuebra(c.entao.charAt(0).toUpperCase() + c.entao.slice(1))}</p>
    </li>
  )
}

const junto = (c) => (c == null ? '—' : c >= 0.8 ? 'muito juntos' : c >= 0.6 ? 'juntos' : c >= 0.3 ? 'pouco juntos' : 'cada um por si')
const MOEDA = { BTC: 'Bitcoin', ETH: 'Ethereum' }

// BTC x ETH: as contas vêm prontas do servidor; aqui só se escreve em palavras.
function Comparacao({ c }) {
  if (!c) return <p className="vazio">Comparação indisponível agora.</p>
  const t = c.troca
  return (
    <div className="comparacao">
      <div>
        <p className="manchete-dia">{c.barata === 'ETH' ? 'Ethereum está barato em relação ao Bitcoin' : c.barata === 'BTC' ? 'Ethereum está caro em relação ao Bitcoin' : 'Os dois estão perto da relação de sempre'}</p>
        <p>1 ETH vale {numero(c.razao, 5)} BTC. A média de 90 dias é {numero(c.razao_media, 5)} ({pctSinal(c.desvio_pct, 1)}).</p>
        <p className="suave">{t
          ? `Para quem tem ${MOEDA[t.de]}: trocar por ${MOEDA[t.para]} e destrocar quando a relação voltar à média daria cerca de ${numero(t.ganho_pct, 1)}% a mais de ${MOEDA[t.de]}, já com as taxas. A relação pode não voltar.`
          : 'Sem vantagem clara em trocar um pelo outro agora.'}</p>
        {c.janelas['30d'] < 0.6 && <p className="alerta"><IcAlerta />Os dois andam pouco juntos agora, então essa comparação vale menos.</p>}
      </div>
      <div>
        <p className="ajuda">Quanto os dois andam juntos (1 = sempre)</p>
        <dl className="chave-valor">
          {Object.entries(c.janelas).map(([k, v]) => (
            <Fragment key={k}><dt>{k.replace('d', ' dias')}</dt><dd>{junto(v)} <span className="suave">({numero(v)})</span></dd></Fragment>
          ))}
        </dl>
      </div>
    </div>
  )
}

export function Cenario() {
  const { dados, erro, atualizar } = useConsulta('/cenario', 30000)
  const r = dados?.relatorio
  const [buscando, setBuscando] = useState(false)
  const [retorno, setRetorno] = useState('')
  async function refazer() {
    setBuscando(true); setRetorno('')
    const antes = r.gerado_ms
    let novo = null
    if ((await post('/cenario/atualizar').catch(() => null))?.ok) {
      for (let i = 0; i < 45 && !novo; i++) { // a IA pode demorar; espera até 90 s
        await new Promise((ok) => setTimeout(ok, 2000))
        const rel = await get('/cenario').then((d) => d.relatorio).catch(() => null)
        if (rel?.gerado_ms > antes) novo = rel
      }
    }
    await atualizar()
    setRetorno(!novo ? 'Não saiu agora. Confira se o robô está ligado e tente de novo.'
      : novo.aviso_ia ? 'Atualizado, mas sem a IA: veja o motivo no alto da página.' : 'Notícias e resumo atualizados.')
    setBuscando(false)
  }
  if (!r) return (
    <div className="pagina-estreita">
      <section className="cartao" aria-labelledby="h-cen"><h2 id="h-cen">Cenário do dia</h2>
        <p className="vazio">{erro ? 'Não consegui carregar o relatório.' : 'O primeiro relatório aparece em instantes. Ele é refeito a cada 4 horas.'}</p>
      </section>
    </div>
  )
  return (
    <div className="cenario">
      <div className="cen-esq">
        <section className="cartao o-res" aria-labelledby="h-cen">
          <header><h2 id="h-cen">Cenário do dia</h2><span className={`pilula vies-${r.vies}`}>{VIES[r.vies]}</span></header>
          <p className="manchete-dia">{semQuebra(r.resumo[0])}</p>
          {r.resumo.length > 1 && <ul className="filas">{r.resumo.slice(1).map((l, i) => <li key={i}>{semQuebra(l)}</li>)}</ul>}
          {r.aviso_ia && <p className="alerta"><IcAlerta />A análise por IA não saiu: {r.aviso_ia}. Este relatório usa só o gráfico.</p>}
          <div className="linha-btn"><button className="btn" disabled={buscando} onClick={refazer}>{buscando ? 'Atualizando…' : 'Atualizar notícias e resumo'}</button></div>
          <p className="ajuda" role="status">{retorno}</p>
          <p className="ajuda">{quemEscreveu(r)} Automático a cada 4 horas. Não é recomendação de investimento.</p>
        </section>
        <div className="estica o-se">
          <section className="cartao" aria-labelledby="h-se">
            <h2 id="h-se">Se acontecer</h2>
            <ul className="filas">{r.cenarios.map((c, i) => <Cenarinho key={i} c={c} preco={r.preco} />)}</ul>
          </section>
        </div>
      </div>
      <div className="cen-lado">
        <section className="cartao o-est" aria-labelledby="h-est">
          <h2 id="h-est">Estratégia que combina</h2>
          <p className="grande-medio">{NOME_ESTRATEGIA[r.estrategia]}</p>
          <p className="suave">{r.porque_estrategia}</p>
        </section>
        {r.eventos && <div className="estica o-ag"><Agenda eventos={r.eventos} fonte={r.fonte_calendario} /></div>}
      </div>
      {r.correlacao !== undefined && (
        <div className="estica inteiro o-cor">
          <section className="cartao" aria-labelledby="h-cor">
            <h2 id="h-cor">Bitcoin e Ethereum</h2>
            <Comparacao c={r.correlacao} />
          </section>
        </div>
      )}
      <div className={`estica o-not ${r.macro?.length ? '' : 'inteiro'}`}>
        <section className="cartao" aria-labelledby="h-not">
          <header><h2 id="h-not">Notícias</h2><span className="rotulo">{r.fonte && `${r.fonte}, `}buscadas às {hora(r.noticias_ms ?? r.gerado_ms)}</span></header>
          {r.noticias.length === 0 ? <p className="vazio">Notícias indisponíveis agora.</p> : <Manchetes itens={r.noticias} />}
        </section>
      </div>
      {r.macro?.length > 0 && (
        <div className="estica o-eco">
          <section className="cartao" aria-labelledby="h-eco">
            <h2 id="h-eco">Economia</h2>
            <Manchetes itens={r.macro} />
          </section>
        </div>
      )}
    </div>
  )
}

export function Decisao({ e, executar, confirmar }) {
  const d = e.decisao, ganhou = d.origem === 'ENCERRADO_SG', vm = d.vender_mesmo_assim
  return (
    <section className={`cartao decisao ${ganhou ? 'ganho-borda' : 'perda-borda'}`} aria-labelledby="h-dec">
      <h2 id="h-dec">{ganhou ? 'Meta de ganho atingida' : 'Stop-Loss acionado'}</h2>
      <p className="suave">{ganhou ? 'O robô parou para proteger o seu ganho. O que você quer fazer agora?' : 'O preço caiu até o limite de proteção. O robô parou. O que você quer fazer agora?'}</p>
      {vm?.motivo && (
        <div className="aviso-faixa"><b>A conversão do lucro foi bloqueada</b> porque {vm.motivo === 'robô pausado' ? 'o robô está pausado' : 'a operação ou o total está no negativo'}.
          {vm.viavel && <div className="linha-btn" style={{ marginTop: '0.6rem' }}>
            <button className="btn" onClick={() => confirmar({ titulo: 'Vender mesmo assim?', texto: `Vende ${numero(vm.qtd, 6)} ${e.carteira.moeda_principal} a mercado. Isso não pode ser desfeito.`, rotulo: 'Vender mesmo assim', perigo: true, acao: () => executar('vender_mesmo_assim', {}, d.operacao_id, null, 'Venda feita.') })}>Vender mesmo assim</button>
          </div>}
        </div>
      )}
      <ul className="lista">
        {d.opcoes.map((o) => {
          const [nome, desc] = NOME_OPCAO[o.id] ?? [o.id, '']
          const bloqueada = o.viavel === false
          return (
            <li key={o.id} className="item opcao-decisao">
              <div><b>{nome}</b><div className="ajuda">{desc}</div></div>
              <div className="ajuda detalhes">
                <span>{o.id === 'vender' ? `Você fica com cerca de ${numero(o.usdt_resultante, 2)} USDT` : `Moeda do robô depois: ${numero(o.moeda_resultante, 6)} ${e.carteira.moeda_principal}`}</span>
                {Number(o.custo_moeda) > 0 && <span>Custo: {numero(o.custo_moeda, 6)}</span>}
                {o.preco && <span>Preço da ordem: {numero(o.preco, 2)}</span>}
                {bloqueada && <span>Indisponível agora</span>}
              </div>
              <div><button className="btn" disabled={bloqueada} aria-label={`Escolher: ${nome}`}
                onClick={() => confirmar({ titulo: nome, texto: desc, rotulo: 'Confirmar', acao: () => executar('decidir', { opcao: o.id }, d.operacao_id, null, 'Feito.') })}>Escolher</button></div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

export function Propostas({ avisos, g, executar }) {
  const abertas = (avisos ?? []).filter((a) => a.acao === 'aprovar_sg' && a.acao_estado === 'pendente' && g && a.operacao === g.operacao_id)
  return abertas.map((a) => {
    const { novo_sg: novo, motivo } = JSON.parse(a.acao_dados || '{}')
    return (
      <section key={a.id} className="cartao" aria-label="Proposta do robô">
        <h2>Subir o Stop-Gain?</h2>
        <p className="suave">O robô sugere mover o Stop-Gain para {numero(novo, 2)}{motivo ? ` porque ${motivo}` : ''}. Só muda se você aprovar.</p>
        <div className="linha-btn">
          <button className="btn primario" onClick={() => executar('aprovar_sg', {}, a.operacao, a.id, 'Stop-Gain atualizado.')}>Aprovar</button>
          <button className="btn" onClick={() => executar('recusar_sg', {}, a.operacao, a.id, 'Proposta recusada.')}>Recusar</button>
        </div>
      </section>
    )
  })
}

// Onde o preço está entre o Stop-Loss e o Stop-Gain.
export function Protecao({ g }) {
  const b = g?.barra
  if (!b) return null
  return (
    <section className="cartao" aria-labelledby="h-prot">
      <h2 id="h-prot" className="rotulo-h">Proteção</h2>
      <div className="trilho" role="img" aria-label={`Preço ${numero(b.preco, 2)}, entre o Stop-Loss ${numero(b.sl, 2)} e o Stop-Gain ${numero(b.sg, 2)}`}>
        <div className="marcador" style={{ '--pos': `${Number(b.pos) * 100}%` }}><span /></div>
      </div>
      <div className="extremos">
        <div><span className="rotulo">Stop-Loss</span><b>{numero(b.sl, 2)}</b><span className="perda">{pctSinal(b.sl_pct)}</span></div>
        <div className="dir"><span className="rotulo">Stop-Gain</span><b>{numero(b.sg, 2)}</b><span className="ganho">{pctSinal(b.sg_pct)}</span></div>
      </div>
    </section>
  )
}

export function ProximasOrdens({ g }) {
  if (!g) return null
  const linha = (n, nome) => n && (
    <tr key={nome}><th scope="row">{nome}</th><td>{numero(n.preco, 2)}</td><td>{pctSinal(n.dist_pct)}</td><td>{numero(n.quantidade, 6)}</td></tr>
  )
  return (
    <section className="cartao" aria-labelledby="h-prox">
      <h2 id="h-prox" className="rotulo-h">Próximas ordens</h2>
      {g.proxima_venda || g.proxima_compra ? (
        <table className="tabela" aria-labelledby="h-prox">
          <thead><tr><th scope="col">Ordem</th><th scope="col">Preço</th><th scope="col">Distância</th><th scope="col">Quantidade</th></tr></thead>
          <tbody>{linha(g.proxima_venda, 'Venda')}{linha(g.proxima_compra, 'Compra')}</tbody>
        </table>
      ) : <p className="vazio">Sem ordens abertas agora.</p>}
      {g.pausado && <p className="ajuda">O robô está pausado: as ordens ficam pendentes até você retomar.</p>}
    </section>
  )
}

export function CarteiraResumo({ e }) {
  const c = e.carteira, tot = c.total_referencia
  const moedas = c.moedas.length ? c.moedas : Object.entries(e.config.carteira_paper).map(([moeda, total]) => ({ moeda, total, livre: total }))
  return (
    <section className="cartao" aria-labelledby="h-cr">
      <header><h2 id="h-cr">Carteira</h2><a className="link" href="#/carteira">Ver tudo</a></header>
      <dl className="chave-valor">
        {moedas.map((m) => <FragmentoMoeda key={m.moeda} m={m} />)}
      </dl>
      {tot && <p className="referencia"><span className="tag-ref">referência</span><span>≈ {numero(tot.usdt, 2)} USDT</span>{tot.brl && <span>≈ R$ {numero(tot.brl, 2)}</span>}</p>}
    </section>
  )
}
const FragmentoMoeda = ({ m }) => (<><dt>{m.moeda}</dt><dd>{numero(m.total ?? m.livre, m.moeda === 'BTC' ? 6 : 2)}</dd></>)

export function Risco({ e }) {
  const r = e.risco, moeda = e.carteira.moeda_principal
  if (!r) return null
  return (
    <section className="cartao" aria-labelledby="h-risco">
      <h2 id="h-risco">Risco e exposição</h2>
      <dl className="chave-valor">
        <dt>Maior queda</dt><dd>{r.pior_queda_pct == null ? '—' : `${numero(r.pior_queda_pct, 2)}%`}</dd>
        <dt>{moeda} em ordens</dt><dd>{r.moeda_em_ordens_pct == null ? '—' : `${numero(r.moeda_em_ordens_pct, 0)}%`}</dd>
        <dt>USDT livre</dt><dd>{numero(r.usdt_livre, 2)}</dd>
        <dt>Taxas, em USDT</dt><dd>{numero(r.taxas_usdt, 2)}</dd>
        <dt>Ciclos no total</dt><dd>{r.ciclos?.total ?? '—'}</dd>
      </dl>
    </section>
  )
}

// Curva do ganho: uma linha, sem eixos, com a linha do zero. Os pontos vêm prontos do robô.
export function Curva({ moeda }) {
  const [pts, setPts] = useState(null)
  useEffect(() => {
    let vivo = true
    const buscar = () => get('/curva').then((d) => vivo && setPts(d)).catch(() => {})
    buscar(); const t = setInterval(() => { if (!document.hidden) buscar() }, 30000)
    return () => { vivo = false; clearInterval(t) }
  }, [])
  const W = 320, H = 96
  const v = (pts ?? []).map((p) => Number(p.ganho))
  let desenho = null
  if (v.length >= 2) {
    const lo = Math.min(0, ...v), hi = Math.max(0, ...v), f = (hi - lo) || 1
    const y = (x) => 6 + (H - 12) * (1 - (x - lo) / f)
    const xs = (i) => (i / (v.length - 1)) * W
    desenho = (
      <svg viewBox={`0 0 ${W} ${H}`} className="curva" role="img" aria-label={`Curva do ganho em ${moeda}, de ${comSinal(pts[0].ganho, 6)} a ${comSinal(pts.at(-1).ganho, 6)}`} preserveAspectRatio="none">
        <line className="zero" x1="0" x2={W} y1={y(0)} y2={y(0)} />
        <polyline points={v.map((x, i) => `${xs(i)},${y(x)}`).join(' ')} />
      </svg>
    )
  }
  return (
    <section className="cartao" aria-labelledby="h-curva">
      <header><h2 id="h-curva">Curva do ganho</h2>{v.length >= 2 && <span className={`forte ${sinalDe(pts.at(-1).ganho)}`}>{comSinal(pts.at(-1).ganho, 6)} {moeda}</span>}</header>
      {desenho ?? <p className="vazio">A curva aparece depois de alguns minutos de operação.</p>}
      {desenho && <p className="ajuda">Desde {dataHora(pts[0].tempo_ms)}. A linha reta marca o zero: acima dela, você está ganhando em {moeda}.</p>}
    </section>
  )
}

export function Historico({ lado, aoMudarLado }) {
  const [linhas, setLinhas] = useState(null)
  const [erro, setErro] = useState(false)
  useEffect(() => {
    let vivo = true
    const buscar = () => get(`/historico?limite=200${lado ? `&lado=${lado}` : ''}`).then((d) => { if (vivo) { setLinhas(d); setErro(false) } }).catch(() => vivo && setErro(true))
    setLinhas(null); buscar(); const t = setInterval(() => { if (!document.hidden) buscar() }, 5000)
    return () => { vivo = false; clearInterval(t) }
  }, [lado])
  return (
    <div className="pagina-larga">
      <section className="cartao" aria-labelledby="h-hist">
        <header>
          <h2 id="h-hist">Execuções</h2>
          <div role="radiogroup" aria-label="Filtrar por lado" className="seg">
            {[['', 'Todas'], ['BUY', 'Compras'], ['SELL', 'Vendas']].map(([id, nome]) => <button key={id} role="radio" aria-checked={(lado || '') === id} onClick={() => aoMudarLado(id)}>{nome}</button>)}
          </div>
        </header>
        {erro && !linhas && <p className="aviso-faixa mau" role="alert">Não consegui carregar o histórico.</p>}
        {!linhas && !erro && <div className="carregando" />}
        {linhas && linhas.length === 0 && <p className="vazio">Nenhuma ordem executada ainda. As execuções aparecem aqui assim que o preço tocar uma ordem da grade.</p>}
        {linhas && linhas.length > 0 && (
          <div className="rolagem">
            <table className="tabela execucoes" aria-label="Ordens executadas">
              <thead><tr><th scope="col">Hora</th><th scope="col">Lado</th><th scope="col">Origem</th><th scope="col">Preço</th><th scope="col">Quantidade</th><th scope="col">Valor (USDT)</th><th scope="col">Taxa</th></tr></thead>
              <tbody>{linhas.map((l, i) => (
                <tr key={`${l.tempo_ms}-${i}`}><td className="e-hora">{dataHora(l.tempo_ms)}</td><th scope="row">{l.lado === 'BUY' ? 'Compra' : 'Venda'}</th><td className="e-origem">{l.tipo === 'mercado' ? 'A mercado' : 'Grade'}</td>
                  <td data-rotulo="Preço">{numero(l.preco, 2)}</td><td data-rotulo="Quantidade">{numero(l.quantidade, 6)}</td><td data-rotulo="Valor (USDT)">{numero(l.valor, 2)}</td><td data-rotulo="Taxa">{numero(l.taxa, l.moeda_taxa === 'BTC' ? 8 : 4)} {l.moeda_taxa}</td></tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
