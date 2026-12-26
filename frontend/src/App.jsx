import { useEffect, useRef, useState } from 'react'
import { enviarComando, post } from './api.js'
import { Avisos, Carteira, CarteiraResumo, Cenario, Curva, Decisao, Grade, Recompra, Historico, NOME_ESTADO, ProximasOrdens, Propostas, Protecao, Resumo, ResumoCenario, Risco, SemOperacao } from './Paginas.jsx'
import { dataHora, hora } from './format.js'
import { Dialogo, Engrenagem, IcHistorico, IcAlerta, IcAvisos, IcCarteira, IcCenario, IcGrade, IcInicio, IcOk, useConsulta, useModo, useRota, useTema } from './ui.jsx'
import Config from './Config.jsx'
import Grafico from './Grafico.jsx'
import Iniciar from './Iniciar.jsx'
import { criarPilha } from './toasts.js'

const BASICO = [['/inicio', 'Início', IcInicio], ['/carteira', 'Carteira', IcCarteira], ['/avisos', 'Avisos', IcAvisos], ['/config', 'Ajustes', Engrenagem]]
const AVANCADO = [['/grade', 'Grade', IcGrade], ['/historico', 'Histórico', IcHistorico], ['/cenario', 'Cenário', IcCenario]]

export default function App() {
  const { dados: e, erro, atualizar } = useConsulta('/estado', 3000)
  const { dados: avisos, atualizar: atualizarAvisos } = useConsulta('/notificacoes', 5000)
  const [tema, definirTema] = useTema()
  const [avancado, setAvancado] = useModo()
  const [rota, ir] = useRota()
  const [dlg, setDlg] = useState(null) // 'iniciar' | { confirmar }
  const [toast, setToast] = useState(null)
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => { if (toast) { const t = setTimeout(() => setToast(null), 4500); return () => clearTimeout(t) } }, [toast])
  // Páginas do Avançado não existem no Básico: volta ao início em vez de mostrar tela vazia.
  const caminho = !avancado && AVANCADO.some(([c]) => c === rota.caminho) ? '/inicio' : rota.caminho
  const nomeTela = [...BASICO, ...AVANCADO].find(([c]) => c === caminho)?.[1]
  useEffect(() => { document.title = nomeTela ? `${nomeTela} - Assistente de Trading` : 'Assistente de Trading' }, [nomeTela])

  useEffect(() => { if (caminho !== rota.caminho) ir(caminho) }, [caminho, rota.caminho])

  // Teclado: quando o botão focado some (operação iniciou ou parou), o foco vai para o conteúdo, não para o começo da página.
  const usouFoco = useRef(false)
  useEffect(() => {
    const marcar = () => { usouFoco.current = true }
    addEventListener('focusin', marcar)
    return () => removeEventListener('focusin', marcar)
  }, [])
  useEffect(() => {
    if (usouFoco.current && document.activeElement === document.body) document.getElementById('conteudo')?.focus({ preventScroll: true })
  }, [e?.grade?.estado, e?.decisao?.opcoes?.length])

  async function executar(tipo, dados, operacao, evento_id, ok = 'Pronto.') {
    setOcupado(true)
    const r = await enviarComando(tipo, { dados, operacao, evento_id })
    setOcupado(false)
    setToast(r.ok ? ok : String(r.resultado).replace(/^rejeitado: /, '').replace(/^./, (c) => c.toUpperCase()))
    atualizar(); atualizarAvisos()
    return r
  }
  const confirmar = (c) => setDlg({ confirmar: c })
  const cancelarRecompra = () => confirmar({ titulo: 'Cancelar a recompra?', texto: 'A ordem que espera no mercado será cancelada.', rotulo: 'Cancelar recompra', acao: () => executar('cancelar_recompra', {}, e.grade.operacao_id, null, 'Recompra cancelada.') })

  if (!e) return <main className="miolo"><Esqueleto erro={erro} /></main>
  const g = e.grade, op = e.carteira.operacao, ativo = e.carteira.robo.ativo
  const testnet = e.config.modo === 'testnet'
  const naoLidos = (avisos ?? []).filter((a) => !a.lida).length
  const itens = avancado ? [...BASICO.slice(0, 3), ...AVANCADO, BASICO[3]] : BASICO
  const detalheRobo = avancado
  const titulo = itens.find(([c]) => c === caminho)?.[1] ?? 'Início'

  return (
    <div className="casca">
      <a className="pular" href="#conteudo" onClick={(ev) => { ev.preventDefault(); document.getElementById('conteudo')?.focus() }}>Pular para o conteúdo</a>
      <nav className="lateral" aria-label="Principal">
        <div className="marca">Assistente de Trading</div>
        <ul>
          {itens.map(([c, nome, Icone]) => (
            <li key={c} className={AVANCADO.some(([x]) => x === c) ? 'novo' : ''}>
              <a href={`#${c}`} aria-current={caminho === c ? 'page' : undefined}>
                <Icone /><span>{nome}</span>
                {c === '/avisos' && naoLidos > 0 && <span className="contador" aria-label={`${naoLidos} não lidos`}>{naoLidos}</span>}
              </a>
            </li>
          ))}
        </ul>
        <div className="lateral-pe">
          <div role="radiogroup" aria-label="Modo da tela" className="seg cheio">
            <button role="radio" aria-checked={!avancado} onClick={() => setAvancado(false)}>Básico</button>
            <button role="radio" aria-checked={avancado} onClick={() => setAvancado(true)}>Avançado</button>
          </div>
        </div>
      </nav>

      <div className="coluna">
        <header className="topo">
          <h1>{titulo}</h1>
          <div className="topo-estado">
            {testnet && <span className="pilula testnet">Testnet</span>}
            <EstadoRobo ativo={ativo} detalhe={e.robo_detalhe} clicavel={detalheRobo} />
          </div>
        </header>

        <main className="miolo" id="conteudo" tabIndex={-1} key={caminho}>
          {erro && <p className="aviso-faixa mau" role="alert">Sem conexão com o robô. Mostrando o último dado recebido.</p>}
          {!ativo && !erro && <p className="aviso-faixa" role="status">O robô está sem sinal há mais de 90 segundos. Veja se o programa está rodando.</p>}

          {caminho === '/inicio' && (
            <>
              <Recompra g={g} aoCancelar={cancelarRecompra} />
              {g && g.estado !== 'OPERANDO' && e.decisao && <Decisao e={e} executar={executar} confirmar={confirmar} />}
              <Propostas avisos={avisos} g={g} executar={executar} />
              <div className="inicio">
                {/* Duas colunas que terminam alinhadas: o gráfico (esquerda) e o aviso (direita) esticam para tampar qualquer sobra. */}
                <div className="inicio-principal">
                  <div className="o1 estica"><div className="inicio-grafico cartao"><Grafico avancado={avancado} grade={g} intervalo={rota.params.i || '15m'} aoMudarIntervalo={(i) => ir('/inicio', { i })} /></div></div>
                  <div className="o4"><ProximasOrdens g={g} /></div>
                  {op && <div className="o9"><ResumoCenario /></div>}
                  {avancado && op && <div className="o8"><Curva moeda={e.carteira.moeda_principal} /></div>}
                </div>
                <div className="inicio-lateral">
                  <div className="o2">{op ? <Resumo e={e} avancado={avancado} /> : <SemOperacao testnet={testnet} aoIniciar={() => setDlg('iniciar')} />}</div>
                  {!op && <div className="o9"><ResumoCenario /></div>}
                  <div className="o3"><Protecao g={g} /></div>
                  {avancado && <div className="o7"><Risco e={e} /></div>}
                  <div className="o5 estica"><CarteiraResumo e={e} /></div>
                </div>
              </div>
            </>
          )}
          {caminho === '/carteira' && <Carteira e={e} avancado={avancado} />}
          {caminho === '/avisos' && <Avisos avisos={avisos} aoLer={async (id) => { await post(`/notificacoes/${id}/lida`); atualizarAvisos() }}
            aoLerTodos={async (ate) => {
              const r = await post('/notificacoes/lidas', { ate }).catch(() => ({ ok: false }))
              setToast(r.ok ? 'Avisos marcados como lidos.' : 'Não foi possível marcar. Tente de novo.')
              await atualizarAvisos()
              return r.ok
            }} />}
          {caminho === '/grade' && <Grade e={e} aoCancelarRecompra={cancelarRecompra} />}
          {caminho === '/historico' && <Historico lado={rota.params.lado} aoMudarLado={(l) => ir('/historico', l ? { lado: l } : {})} />}
          {caminho === '/cenario' && <Cenario />}
          {caminho === '/config' && <Config config={e.config} aoMudar={atualizar} avisar={setToast} tema={tema} definirTema={definirTema} avancado={avancado} setAvancado={setAvancado} />}
        </main>
      </div>

      <div className="barra-acao">
        {(!g || g.estado === 'PARADO') && <button className="btn primario grande-btn" onClick={() => setDlg('iniciar')}>Iniciar operação</button>}
        {g && g.estado === 'OPERANDO' && (
          <>
            <button className="btn primario grande-btn" disabled={ocupado} onClick={() => executar(g.pausado ? 'retomar' : 'pausar', {}, g.operacao_id, null, g.pausado ? 'Robô retomado.' : 'Robô pausado.')}>{g.pausado ? 'Retomar robô' : 'Pausar robô'}</button>
            <button className="btn perigo" onClick={() => confirmar({ titulo: 'Parar tudo?', texto: 'As ordens abertas serão canceladas e o robô para de operar. Nada é vendido.', rotulo: 'Parar tudo', perigo: true, acao: () => executar('parar_tudo', {}, g.operacao_id, null, 'Operação parada.') })}>Parar tudo</button>
          </>
        )}
        {g && g.estado !== 'OPERANDO' && g.estado !== 'PARADO' && <span className="suave">Escolha uma opção no início para continuar. {NOME_ESTADO[g.estado]}.</span>}
      </div>

      <PilhaAvisos avisos={avisos} abrir={async (a) => { ir('/avisos'); await post(`/notificacoes/${a.id}/lida`); atualizarAvisos() }} />

      <Iniciar testnet={testnet} aberto={dlg === 'iniciar'} aoFechar={() => setDlg(null)} estrategias={e.estrategias} aoConcluir={(m) => { setDlg(null); setToast(m); atualizar() }} />
      <Confirmar dados={dlg?.confirmar} aoFechar={() => setDlg(null)} />
      {/* a região existe sempre: se nascesse junto com o texto, o leitor de tela poderia não anunciar */}
      <div role="status" style={{ position: 'absolute' }}>{toast && <div className="toast">{toast}</div>}</div>
    </div>
  )
}

// Os toasts são nós próprios (toasts.js); o React só entrega a lista.
function PilhaAvisos({ avisos, abrir }) {
  const caixa = useRef(null), pilha = useRef(null), aoAbrir = useRef(abrir)
  aoAbrir.current = abrir
  useEffect(() => {
    pilha.current = criarPilha(caixa.current, { abrir: (a) => aoAbrir.current(a) })
    return () => pilha.current.destruir()
  }, [])
  useEffect(() => { if (avisos) pilha.current.atualizar(avisos) }, [avisos])
  return <div className="pilha-avisos" ref={caixa} />
}

function Esqueleto({ erro }) {
  return erro
    ? <p className="aviso-faixa mau" role="alert">Não consegui falar com o robô. Ele está ligado? Rode <code>python scripts/rodar_robo.py</code>.</p>
    : <><div className="carregando" /><div className="carregando" /></>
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

// Indicador de estado do robô. No Avançado vira botão e abre uma janela flutuante com os detalhes.
function EstadoRobo({ ativo, detalhe, clicavel }) {
  const [aberto, setAberto] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    if (!aberto) return
    const fora = (ev) => { if (!ref.current?.contains(ev.target)) setAberto(false) }
    const esc = (ev) => { if (ev.key === 'Escape') setAberto(false) }
    addEventListener('pointerdown', fora); addEventListener('keydown', esc)
    return () => { removeEventListener('pointerdown', fora); removeEventListener('keydown', esc) }
  }, [aberto])
  useEffect(() => { if (!clicavel) setAberto(false) }, [clicavel])
  const rotulo = <>{ativo ? <IcOk /> : <IcAlerta />}{ativo ? 'Robô ativo' : 'Robô inativo'}</>
  if (!clicavel) return <span className={`pilula estado ${ativo ? 'bom' : 'ruim'}`} role="status">{rotulo}</span>
  const mercadoOk = detalhe?.ultima_vela_ms && Date.now() - detalhe.ultima_vela_ms < 3 * 60 * 1000
  return (
    <div className="estado-robo" ref={ref}>
      <button className={`pilula estado ${ativo ? 'bom' : 'ruim'}`} aria-expanded={aberto} aria-controls="janela-robo" onClick={() => setAberto(!aberto)}>{rotulo}</button>
      <div className="janela" id="janela-robo" role="dialog" aria-label="Estado do robô" data-aberto={aberto || undefined}>
          <dl className="chave-valor">
            <dt>Modo</dt><dd>{detalhe.modo === 'testnet' ? 'Testnet da Binance' : 'Simulação'}</dd>
            <dt>Último sinal do robô</dt><dd>{hora(detalhe.ultimo_sinal_ms)}</dd>
            <dt>Dados de mercado</dt><dd>{mercadoOk ? 'Chegando' : 'Sem dados recentes'}</dd>
            <dt>Última vela recebida</dt><dd>{hora(detalhe.ultima_vela_ms)}</dd>
            <dt>Operando desde</dt><dd>{dataHora(detalhe.desde_ms)}</dd>
          </dl>
      </div>
    </div>
  )
}
