import { comSinal, hora, numero, sinalDe } from './format.js'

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
  const op = e.carteira.operacao, moeda = e.carteira.moeda_principal, ganho = op.ganho_em_moeda.total
  return (
    <section className="cartao resumo" aria-labelledby="h-res">
      <header>
        <h2 id="h-res" className="rotulo-h">Ganho sobre só segurar</h2>
        <span className="pilula">{op.pausado ? 'Pausado' : (NOME_ESTADO[op.estado] ?? op.estado)}</span>
      </header>
      <div className={`grande ${sinalDe(ganho)}`}>{comSinal(ganho, 6)}<span className="un">{moeda}</span></div>
      <p className="suave pequeno">Quanto a mais de {moeda} você tem, comparado a ter ficado parado. Já descontadas as taxas.</p>
      <dl className="metricas">
        <div><dt>Moeda na operação</dt><dd>{numero(op.moeda_do_robo, 6)} {moeda}</dd></div>
        <div><dt>Vendas e compras completas</dt><dd>{op.ciclos.operacao_atual}</dd></div>
        {avancado && <>
          <div><dt>Variação da moeda</dt><dd>{comSinal(op.variacao_moeda.valor, 6)} {moeda}</dd></div>
          <div><dt>Maior queda</dt><dd>{op.pior_queda_pct == null ? '—' : `${numero(op.pior_queda_pct, 2)}%`}</dd></div>
          <div><dt>Estratégia</dt><dd className="cap">{op.estrategia}</dd></div>
          <div><dt>Ganho total, todas as operações</dt><dd>{comSinal(op.ganho_em_moeda.total, 6)} {moeda}</dd></div>
        </>}
      </dl>
    </section>
  )
}

export function SemOperacao({ aoIniciar }) {
  return (
    <section className="cartao" aria-labelledby="h-sem">
      <h2 id="h-sem">Nenhuma operação em andamento</h2>
      <p className="suave">Escolha a estratégia e quanto do seu Bitcoin o robô pode usar. Tudo em simulação.</p>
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
        <header><h2 id="h-cart">Sua carteira</h2><span className="rotulo">Simulação</span></header>
        <table className="tabela">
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
          <p className="ajuda">Soma das taxas da operação, em valor de referência. Descontadas do ganho mostrado no início.</p>
        </section>
      )}
    </div>
  )
}

export function Avisos({ avisos, aoLer }) {
  const lista = avisos ?? []
  return (
    <div className="pagina-estreita">
      <section className="cartao" aria-labelledby="h-av">
        <h2 id="h-av">Avisos</h2>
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

export function Grade({ e, aoCancelarRecompra }) {
  const g = e.grade
  if (!g) return <div className="pagina-estreita"><section className="cartao"><h2>Grade</h2><p className="vazio">Sem operação em andamento. A grade aparece quando você iniciar uma.</p></section></div>
  return (
    <div className="pagina-estreita">
      <section className="cartao" aria-labelledby="h-gr">
        <h2 id="h-gr">Marcos da operação</h2>
        <dl className="metricas">
          <div><dt>Preço de início</dt><dd>{numero(g.p0, 2)}</dd></div>
          <div><dt>Stop-Loss</dt><dd>{g.sl ? numero(g.sl, 2) : 'Sem'}</dd></div>
          <div><dt>Stop-Gain</dt><dd>{g.sg ? numero(g.sg, 2) : 'Sem'}</dd></div>
          <div><dt>Espaçamento</dt><dd>{numero(Number(g.espaco) * 100, 2)}%</dd></div>
        </dl>
      </section>
      <section className="cartao" aria-labelledby="h-ord">
        <h2 id="h-ord">Ordens da grade</h2>
        <table className="tabela">
          <thead><tr><th scope="col">Lado</th><th scope="col">Preço</th><th scope="col">Quantidade</th><th scope="col">Situação</th></tr></thead>
          <tbody>{g.niveis.map((n) => (
            <tr key={n.degrau}><th scope="row">{n.lado === 'BUY' ? 'Compra' : 'Venda'}</th><td>{numero(n.preco, 2)}</td><td>{numero(n.quantidade, 6)}</td><td>{n.pendente ? 'Pendente' : 'Aberta'}</td></tr>
          ))}</tbody>
        </table>
        {g.recompra_limite && (
          <div className="aviso-faixa">Há uma ordem de recompra esperando no mercado.
            <div className="linha-btn" style={{ marginTop: '0.6rem' }}><button className="btn" onClick={aoCancelarRecompra}>Cancelar recompra</button></div>
          </div>
        )}
      </section>
    </div>
  )
}

export function Cenario() {
  return (
    <div className="pagina-estreita">
      <section className="cartao" aria-labelledby="h-cen"><h2 id="h-cen">Cenário do dia</h2><p className="suave">Resumo do mercado e notícias do Bitcoin. Chega na Fase 9.</p></section>
      <section className="cartao" aria-labelledby="h-cor"><h2 id="h-cor">Correlação</h2><p className="suave">Como o Bitcoin anda junto de outras moedas. Chega na Fase 10.</p></section>
    </div>
  )
}

export function Decisao({ e, executar, confirmar }) {
  const d = e.decisao, ganhou = d.origem === 'ENCERRADO_SG', vm = d.vender_mesmo_assim
  return (
    <section className={`cartao decisao ${ganhou ? 'ganho-borda' : 'perda-borda'}`} aria-labelledby="h-dec">
      <h2 id="h-dec">{ganhou ? 'Meta de ganho atingida' : 'Stop-Loss acionado'}</h2>
      <p className="suave">{ganhou ? 'O robô parou para proteger o seu ganho. O que você quer fazer agora?' : 'O preço caiu até o limite de proteção. O robô parou. O que você quer fazer agora?'}</p>
      {vm?.conversao_bloqueada && (
        <div className="aviso-faixa"><b>A conversão do lucro foi bloqueada</b> porque a operação ou o total está no negativo.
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
    const novo = JSON.parse(a.acao_dados || '{}').novo_sg
    return (
      <section key={a.id} className="cartao" aria-label="Proposta do robô">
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
