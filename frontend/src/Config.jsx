import { useEffect, useState } from 'react'
import { put, enviarComando } from './api.js'
import { Chave } from './ui.jsx'

const NIVEIS = [
  ['critico', 'Crítico', 'Stop-Loss, Stop-Gain, robô parado.'],
  ['importante', 'Importante', 'Decisões que esperam por você.'],
  ['informativo', 'Informativo', 'Ordens executadas e resumos.'],
]
const TEMAS = [['auto', 'Automático'], ['claro', 'Claro'], ['escuro', 'Escuro']]

export default function Config({ config, aoMudar, avisar, tema, definirTema }) {
  const [niveis, setNiveis] = useState(config.telegram_niveis)
  useEffect(() => setNiveis(config.telegram_niveis), [config.telegram_niveis])

  async function alternarNivel(n, ligado) {
    const novo = ligado ? [...niveis, n] : niveis.filter((x) => x !== n)
    setNiveis(novo)
    const r = await put('/config/telegram-niveis', { niveis: novo })
    if (!r.ok) { setNiveis(niveis); avisar('Não foi possível salvar.') } else aoMudar()
  }
  async function alternarConverter(v) {
    const r = await enviarComando('converter_lucro', { dados: { ligado: v } })
    avisar(r.ok ? (v ? 'Conversão de lucro ligada.' : 'Conversão de lucro desligada.') : r.resultado)
    aoMudar()
  }

  return (
    <div className="pagina-estreita">
      <section className="cartao" aria-labelledby="h-modo">
        <h2 id="h-modo">Modo</h2>
        <div className="chave"><div><div className="forte">Simulação</div><div className="ajuda">Modo atual. Nenhum dinheiro real.</div></div><span className="pilula">Ativo</span></div>
        <div className="chave"><div><div className="forte suave">Conta real</div><div className="ajuda">Disponível na Fase 11, depois dos testes na Binance.</div></div><span className="pilula suave">Em breve</span></div>
      </section>

      <section className="cartao" aria-labelledby="h-lucro">
        <h2 id="h-lucro">Lucro</h2>
        <Chave rotulo="Converter lucro em moeda" descricao="Vende a parte do lucro que sobrou em USDT, só quando a operação e o total estão no positivo."
          ligado={config.converter_lucro} aoMudar={alternarConverter} />
      </section>

      <section className="cartao" aria-labelledby="h-tg">
        <h2 id="h-tg">Avisos no Telegram</h2>
        {NIVEIS.map(([id, nome, desc]) => <Chave key={id} rotulo={nome} descricao={desc} ligado={niveis.includes(id)} aoMudar={(v) => alternarNivel(id, v)} />)}
        <p className="ajuda">Avisos de alta forte sempre vão para o Telegram. Ele só avisa e deixa pausar o robô; o resto é feito aqui.</p>
        <details>
          <summary>Como ligar o Telegram, passo a passo</summary>
          <ol>
            <li>No Telegram, procure <b>@BotFather</b> e envie <code>/newbot</code>. Escolha um nome e guarde o <b>token</b>.</li>
            <li>Abra a conversa com o seu bot e envie uma mensagem qualquer, como “oi”.</li>
            <li>No arquivo <code>.env</code> do projeto, preencha <code>TELEGRAM_TOKEN</code>. Nunca mostre esse token a ninguém.</li>
            <li>No terminal, rode <code>python scripts/telegram_chat_id.py</code> e copie o número para <code>TELEGRAM_CHAT_ID</code>.</li>
            <li>Teste com <code>python scripts/testar_telegram.py</code>. Se a mensagem chegar, reinicie o robô.</li>
          </ol>
        </details>
      </section>

      <section className="cartao" aria-labelledby="h-ap">
        <h2 id="h-ap">Aparência</h2>
        <div role="radiogroup" aria-label="Tema" className="seg">
          {TEMAS.map(([id, nome]) => <button key={id} role="radio" aria-checked={tema === id} onClick={() => definirTema(id)}>{nome}</button>)}
        </div>
      </section>

      <section className="cartao" aria-labelledby="h-cart">
        <h2 id="h-cart">Carteira simulada</h2>
        <dl className="chave-valor"><dt>BTC</dt><dd>{config.carteira_paper.BTC}</dd><dt>USDT</dt><dd>{config.carteira_paper.USDT}</dd></dl>
        <p className="ajuda">Só pode mudar antes da primeira operação.</p>
      </section>
    </div>
  )
}
