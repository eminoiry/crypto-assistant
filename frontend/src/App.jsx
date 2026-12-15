import { useEffect, useState } from 'react'
import { enviarComando, get, post } from './api.js'
import { comSinal, hora, numero, sinalDe } from './format.js'
import { Dialogo, Engrenagem, Lua, useConsulta, useTema } from './ui.jsx'
import Iniciar from './Iniciar.jsx'
import Config from './Config.jsx'

const NOME_ESTADO = { OPERANDO: 'Operando', PAUSADO_SL: 'Parado pelo Stop-Loss', ENCERRADO_SG: 'Encerrado pelo Stop-Gain', PARADO: 'Parado' }
const NOME_OPCAO = {
  manter: ['Manter a moeda', 'Fica como está e espera o mercado.'],
  vender: ['Vender tudo e ficar em USDT', 'Realiza o resultado agora.'],
  recomprar_mercado: ['Recomprar agora', 'Compra a moeda ao preço de mercado.'],
  recomprar_limite: ['Recomprar mais barato', 'Deixa uma ordem esperando. Pode não executar.'],
  reiniciar: ['Reiniciar a grade aqui', 'Começa uma nova operação com o preço atual.'],
}

export default function App() {
  const { dados: e, erro, atualizar } = useConsulta('/estado', 3000)
  const { dados: avisos, atualizar: atualizarAvisos } = useConsulta('/notificacoes', 5000)
  const [tema, trocarTema] = useTema()
  const [dlg, setDlg] = useState(null) // 'iniciar' | 'config' | { confirmar: {...} }
  const [toast, setToast] = useState(null)
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => { if (toast) { const t = setTimeout(() => setToast(null), 4500); return () => clearTimeout(t) } }, [toast])

  async function executar(tipo, dados, operacao, evento_id, ok = 'Pronto.') {
    setOcupado(true)
    const r = await enviarComando(tipo, { dados, operacao, evento_id })
    setOcupado(false)
    setToast(r.ok ? ok : r.resultado)
    atualizar(); atualizarAvisos()
    return r
  }

  if (!e) return <Esqueleto erro={erro} />
  const g = e.grade, op = e.carteira.operacao, ativo = e.carteira.robo.ativo
  const pausado = g?.pausado

  return (
    <>
      <header className="topo">
        <div className="topo-int">
          <h1>Assistente de Trading</h1>
          <span className="pilula" role="status"><span className={`ponto ${ativo ? 'ok' : 'mau'}`} />{ativo ? 'Robô ativo' : 'Robô inativo'}</span>
          <button className="icone-btn" onClick={trocarTema} aria-label={`Tema: ${tema}. Trocar`} title={`Tema: ${tema}`}><Lua /></button>
          <button className="icone-btn" onClick={() => setDlg('config')} aria-label="Configurações"><Engrenagem /></button>
        </div>
      </header>

      <main>
        {erro && <p className="aviso-faixa mau" role="alert">Sem conexão com o robô. Mostrando o último dado recebido.</p>}
        {!ativo && !erro && <p className="aviso-faixa" role="status">O robô está inativo (sem sinal há mais de 90 s). Veja se o programa está rodando.</p>}

        {g && g.estado !== 'OPERANDO' && e.decisao && <Decisao e={e} executar={executar} confirmar={setDlg} />}
        <Propostas avisos={avisos} g={g} executar={executar} />

        {op ? <Resumo e={e} /> : <SemOperacao e={e} />}
        <Carteira e={e} />
        {g && <Avisos avisos={avisos} aoLer={async (id) => { await post(`/notificacoes/${id}/lida`); atualizarAvisos() }} />}

        {g && (
          <section className="cartao" aria-label="Emergência">
            <header><h3>Emergência</h3></header>
            <p className="ajuda">Cancela as ordens abertas e para a operação. Não vende a sua moeda.</p>
            <div className="linha-btn">
              <button className="btn perigo" onClick={() => setDlg({ confirmar: { titulo: 'Parar tudo?', texto: 'As ordens abertas serão canceladas e o robô para de operar. Nada é vendido.', rotulo: 'Parar tudo', perigo: true, acao: () => executar('parar_tudo', {}, g.operacao_id, null, 'Operação parada.') } })}>Parar tudo</button>
            </div>
          </section>
        )}
      </main>

      <div className="barra-acao">
        {!g || g.estado === 'PARADO'
          ? <button className="btn primario" onClick={() => setDlg('iniciar')}>Iniciar operação</button>
          : g.estado === 'OPERANDO'
            ? <button className="btn primario" disabled={ocupado} onClick={() => executar(pausado ? 'retomar' : 'pausar', {}, g.operacao_id, null, pausado ? 'Robô retomado.' : 'Robô pausado.')}>{pausado ? 'Retomar robô' : 'Pausar robô'}</button>
            : <button className="btn" onClick={() => setDlg('iniciar')} disabled>Aguardando a sua decisão</button>}
      </div>

      <Iniciar aberto={dlg === 'iniciar'} aoFechar={() => setDlg(null)} estrategias={e.estrategias}
        aoConcluir={(m) => { setDlg(null); setToast(m); atualizar() }} />
      <Config aberto={dlg === 'config'} aoFechar={() => setDlg(null)} config={e.config} aoMudar={atualizar} avisar={setToast} />
      <Confirmar dados={dlg?.confirmar} aoFechar={() => setDlg(null)} />
      {toast && <div className="toast" role="status">{toast}</div>}
    </>
  )
}

function Esqueleto({ erro }) {
  return <main style={{ paddingTop: '2rem' }}>
    {erro ? <p className="aviso-faixa mau" role="alert">Não consegui falar com o robô. Ele está ligado? Rode <code>python scripts/rodar_robo.py</code>.</p> : <><div className="carregando" /><div className="carregando" /></>}
  </main>
}

function Resumo({ e }) {
  const op = e.carteira.operacao, moeda = e.carteira.moeda_principal
  const ganho = op.ganho_em_moeda.total
  return (
    <section className="cartao" aria-label="Resultado">
      <header>
        <span className="rotulo">Ganho sobre só segurar</span>
        <span className="pilula">{NOME_ESTADO[op.estado] ?? op.estado}{op.pausado ? ' · pausado' : ''}</span>
      </header>
      <div className="destaque">
        <div className={`grande ${sinalDe(ganho)}`} aria-label={`Ganho de ${comSinal(ganho, 6)} ${moeda}`}>{comSinal(ganho, 6)}<span className="un">{moeda}</span></div>
        <p className="suave pequeno">Quanto a mais de {moeda} você tem agora, comparado a ter ficado parado. Já descontadas as taxas.</p>
      </div>
      <div className="grade-2">
        <div className="metrica"><span className="rotulo">Moeda na operação</span><b>{comSinal(op.variacao_moeda.valor, 6)} {moeda}</b></div>
        <div className="metrica"><span className="rotulo">Vendas e compras completas</span><b>{op.ciclos.operacao_atual}</b></div>
        <div className="metrica"><span className="rotulo">Estratégia</span><b style={{ textTransform: 'capitalize' }}>{op.estrategia}</b></div>
        <div className="metrica"><span className="rotulo">Maior queda</span><b>{op.pior_queda_pct == null ? '—' : `${numero(op.pior_queda_pct, 2)}%`}</b></div>
      </div>
    </section>
  )
}

function SemOperacao({ e }) {
  return (
    <section className="cartao" aria-label="Sem operação">
      <h2>Nenhuma operação em andamento</h2>
      <p className="suave">Escolha uma estratégia e quanto da sua moeda o robô pode usar. Tudo em simulação, com dinheiro de mentira.</p>
      {e.mercado.preco && <p className="rotulo">BTC agora: <b style={{ color: 'var(--texto)' }}>{numero(e.mercado.preco, 2)} USDT</b></p>}
    </section>
  )
}

function Carteira({ e }) {
  const { total_referencia: tot, brl_velha } = e.carteira
  // Antes da primeira operação a carteira simulada ainda não existe no banco: mostra a inicial da configuração.
  const moedas = e.carteira.moedas.length ? e.carteira.moedas
    : Object.entries(e.config.carteira_paper).map(([moeda, total]) => ({ moeda, livre: total, em_ordens: '0' }))
  return (
    <section className="cartao" aria-label="Carteira">
      <header><h3>Sua carteira</h3><span className="rotulo">Simulação</span></header>
      <table className="tabela">
        <thead><tr><th scope="col">Moeda</th><th scope="col">Livre</th><th scope="col">Em ordens</th></tr></thead>
        <tbody>{moedas.map((m) => (
          <tr key={m.moeda}><td><b>{m.moeda}</b></td><td>{numero(m.livre, m.moeda === 'BTC' ? 6 : 2)}</td><td>{numero(m.em_ordens, m.moeda === 'BTC' ? 6 : 2)}</td></tr>
        ))}</tbody>
      </table>
      {tot && (
        <p className="referencia">
          <span className="tag-ref">Referência</span>
          <span>≈ {numero(tot.usdt, 2)} USDT</span>
          {tot.brl && <span>≈ R$ {numero(tot.brl, 2)}{brl_velha ? ' (cotação antiga)' : ''}</span>}
        </p>
      )}
    </section>
  )
}

function Decisao({ e, executar, confirmar }) {
  const d = e.decisao, g = e.grade
  const ganhou = d.origem === 'ENCERRADO_SG'
  const r = d.resultado_sg
  return (
    <section className="cartao" aria-label="Decisão" style={{ boxShadow: `inset 0 0 0 2px var(--${ganhou ? 'ganho' : 'perda'})` }}>
      <header><h2>{ganhou ? 'Meta de ganho atingida' : 'Stop-Loss acionado'}</h2></header>
      <p className="suave">{ganhou
        ? 'O robô parou para proteger o seu ganho. O que você quer fazer agora?'
        : 'O preço caiu até o limite de proteção. O robô parou. O que você quer fazer agora?'}</p>
      {d.vender_mesmo_assim?.conversao_bloqueada && (
        <div className="aviso-faixa">
          <b>A conversão do lucro foi bloqueada</b> porque a operação ou o total está no negativo.
          {d.vender_mesmo_assim.viavel && (
            <div className="linha-btn" style={{ marginTop: '0.6rem' }}>
              <button className="btn" onClick={() => confirmar({ confirmar: { titulo: 'Vender mesmo assim?', texto: `Vende ${numero(d.vender_mesmo_assim.qtd, 6)} ${e.carteira.moeda_principal} a mercado. Isso não pode ser desfeito.`, rotulo: 'Vender mesmo assim', perigo: true, acao: () => executar('vender_mesmo_assim', {}, d.operacao_id, null, 'Venda feita.') } })}>Vender mesmo assim</button>
            </div>
          )}
        </div>
      )}
      <ul className="lista">
        {d.opcoes.map((o) => {
          const [nome, desc] = NOME_OPCAO[o.id] ?? [o.id, '']
          const bloqueada = o.viavel === false
          return (
            <li key={o.id} className="item">
              <div><b>{nome}</b><div className="ajuda">{desc}</div></div>
              <div className="ajuda">
                {o.id === 'vender' ? `Você fica com ≈ ${numero(o.usdt_resultante, 2)} USDT` : `Moeda do robô depois: ${numero(o.moeda_resultante, 6)} ${e.carteira.moeda_principal}`}
                {Number(o.custo_moeda) > 0 && ` · custo ${numero(o.custo_moeda, 6)}`}
                {o.preco && ` · a ${numero(o.preco, 2)}`}
                {o.obs && ` · ${o.obs}`}
                {bloqueada && ' · indisponível agora'}
              </div>
              <div><button className="btn" disabled={bloqueada}
                onClick={() => confirmar({ confirmar: { titulo: nome, texto: desc, rotulo: 'Confirmar', acao: () => executar('decidir', { opcao: o.id }, d.operacao_id, null, 'Feito.') } })}>Escolher</button></div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function Propostas({ avisos, g, executar }) {
  const abertas = (avisos ?? []).filter((a) => a.acao === 'aprovar_sg' && a.acao_estado === 'pendente' && g && a.operacao === g.operacao_id)
  return abertas.map((a) => {
    const novo = JSON.parse(a.acao_dados || '{}').novo_sg
    return (
      <section key={a.id} className="cartao" aria-label="Proposta">
        <h2>Subir o Stop-Gain?</h2>
        <p className="suave">O preço subiu. O robô sugere mover o Stop-Gain para {numero(novo, 2)}. Só muda se você aprovar.</p>
        <div className="linha-btn">
          <button className="btn primario" onClick={() => executar('aprovar_sg', {}, a.operacao, a.id, 'Stop-Gain atualizado.')}>Aprovar</button>
          <button className="btn" onClick={() => executar('recusar_sg', {}, a.operacao, a.id, 'Proposta recusada.')}>Recusar</button>
        </div>
      </section>
    )
  })
}

function Avisos({ avisos, aoLer }) {
  const lista = (avisos ?? []).slice(0, 6)
  return (
    <section className="cartao" aria-label="Avisos">
      <header><h3>Últimos avisos</h3></header>
      {lista.length === 0 ? <p className="vazio">Nada por aqui ainda.</p> : (
        <ul className="lista">{lista.map((a) => (
          <li key={a.id} className={`item ${a.nivel}`} style={{ opacity: a.lida ? 0.65 : 1 }}>
            <div className="ajuda"><span className="nivel">{a.nivel}</span> · {hora(a.tempo_ms)}</div>
            <div>{a.mensagem}</div>
            {!a.lida && <div><button className="btn" onClick={() => aoLer(a.id)}>Marcar como lido</button></div>}
          </li>
        ))}</ul>
      )}
    </section>
  )
}

function Confirmar({ dados, aoFechar }) {
  const [fazendo, setFazendo] = useState(false)
  if (!dados) return <Dialogo aberto={false} aoFechar={aoFechar} titulo="Confirmar" />
  return (
    <Dialogo aberto aoFechar={aoFechar} titulo={dados.titulo}>
      <p className="suave">{dados.texto}</p>
      <div className="linha-btn">
        <button className={`btn ${dados.perigo ? 'perigo' : 'primario'}`} disabled={fazendo}
          onClick={async () => { setFazendo(true); aoFechar(); await dados.acao(); setFazendo(false) }}>{dados.rotulo}</button>
        <button className="btn" onClick={aoFechar}>Cancelar</button>
      </div>
    </Dialogo>
  )
}
