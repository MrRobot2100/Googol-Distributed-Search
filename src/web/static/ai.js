// Elemento A: pede a análise da IA por AJAX, para não atrasar os resultados
const box = document.getElementById("ia");
if (box && box.dataset.q) {
  fetch(`/ai/analise?q=${encodeURIComponent(box.dataset.q)}&page=${box.dataset.page}`)
    .then(r => r.json())
    .then(d => { box.textContent = d.texto; })   // textContent: não interpreta HTML da IA
    .catch(() => { box.textContent = "Análise com IA indisponível."; });
}
