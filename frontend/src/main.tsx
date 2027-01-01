import { createRoot } from 'react-dom/client';
import App from './App';
import './styles.css';
import './cinema.css';
import './navigation.css';

const root = document.getElementById('root');
if (!root) throw new Error('Missing application root');
createRoot(root).render(<App />);
