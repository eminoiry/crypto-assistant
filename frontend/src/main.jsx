import { Component } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './styles.css'

// Se algo da tela quebrar, mostra um aviso em vez de uma página em branco (o robô continua rodando).
class Falha extends Component {
  state = { quebrou: false }
  static getDerivedStateFromError() { return { quebrou: true } }
  render() {
    return this.state.quebrou
      ? <main style={{ paddingTop: '2rem' }}><p className="aviso-faixa mau" role="alert">A tela teve um problema. O robô continua funcionando. <button className="btn" onClick={() => location.reload()}>Recarregar</button></p></main>
      : this.props.children
  }
}

createRoot(document.getElementById('raiz')).render(<Falha><App /></Falha>)
