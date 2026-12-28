(() => {
  const state = {
    nomeacoes: [],
    sortField: "numero_portaria",
    sortDir: "asc",
    query: "",
    atualizadoEm: null,
  };

  const els = {
    statTotal: document.getElementById("stat-total"),
    statPeriodo: document.getElementById("stat-periodo"),
    statAtualizado: document.getElementById("stat-atualizado"),
    domLink: document.getElementById("dom-link"),
    searchInput: document.getElementById("search-input"),
    clearSearch: document.getElementById("clear-search"),
    resultCount: document.getElementById("result-count"),
    statusBox: document.getElementById("status-box"),
    tableWrap: document.getElementById("table-wrap"),
    tableBody: document.getElementById("table-body"),
    sortButtons: Array.from(document.querySelectorAll(".sort-btn")),
  };

  function normalizarTexto(texto) {
    return String(texto || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function urlSegura(url) {
    if (!url) return "";
    try {
      const parsed = new URL(url);
      if (parsed.protocol === "https:" || parsed.protocol === "http:") {
        return parsed.href;
      }
    } catch {
      return "";
    }
    return "";
  }

  function parsePortaria(numeroPortaria) {
    const match = String(numeroPortaria || "")
      .trim()
      .match(/^([\d.]+)-(\d{4})$/);
    if (!match) return null;
    return {
      numero: parseInt(match[1].replace(/\./g, ""), 10),
      ano: parseInt(match[2], 10),
    };
  }

  function compararPortarias(a, b) {
    const pa = parsePortaria(a);
    const pb = parsePortaria(b);
    if (pa && pb) {
      if (pa.ano !== pb.ano) return pa.ano - pb.ano;
      if (pa.numero !== pb.numero) return pa.numero - pb.numero;
    }
    return String(a || "").localeCompare(String(b || ""), "pt-BR");
  }

  function formatarDataHora(isoString) {
    if (!isoString) return "Aguardando 1ª execução";
    const data = new Date(isoString);
    if (Number.isNaN(data.getTime())) return isoString;
    return new Intl.DateTimeFormat("pt-BR", {
      dateStyle: "short",
      timeStyle: "short",
      timeZone: "America/Sao_Paulo",
    }).format(data);
  }

  function parseCSV(texto) {
    const limpo = texto.replace(/^\uFEFF/, "");
    const linhas = limpo
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);

    if (linhas.length <= 1) return [];

    const cabecalho = linhas[0].split(";").map((c) => c.trim().toLowerCase());
    const idxPortaria = cabecalho.indexOf("numero_portaria");
    const idxNome = cabecalho.indexOf("nome");
    const idxLink = cabecalho.indexOf("link");

    if (idxPortaria === -1 || idxNome === -1) return [];

    return linhas.slice(1).map((linha) => {
      const cols = linha.split(";");
      return {
        numero_portaria: (cols[idxPortaria] || "").replace(/^"|"$/g, "").trim(),
        nome: (cols[idxNome] || "").replace(/^"|"$/g, "").trim(),
        link: idxLink >= 0 ? (cols[idxLink] || "").replace(/^"|"$/g, "").trim() : "",
      };
    });
  }

  function atualizarIndicadoresOrdenacao() {
    els.sortButtons.forEach((btn) => {
      const campo = btn.dataset.sort;
      const indicator = btn.querySelector(".sort-indicator");
      if (campo === state.sortField) {
        btn.classList.add("active");
        indicator.textContent = state.sortDir === "asc" ? "↑" : "↓";
      } else {
        btn.classList.remove("active");
        indicator.textContent = "↕";
      }
    });
  }

  function renderizarMensagem(titulo, descricao) {
    els.statusBox.innerHTML = "";
    const strong = document.createElement("strong");
    strong.textContent = titulo;
    els.statusBox.appendChild(strong);
    if (descricao) {
      const span = document.createElement("span");
      span.textContent = descricao;
      els.statusBox.appendChild(span);
    }
    els.statusBox.hidden = false;
    els.tableWrap.hidden = true;
  }

  function renderizarTabela() {
    const termo = normalizarTexto(state.query);
    els.clearSearch.hidden = !state.query;

    const filtradas = state.nomeacoes.filter((item) => {
      if (!termo) return true;
      return (
        normalizarTexto(item.nome).includes(termo) ||
        normalizarTexto(item.numero_portaria).includes(termo)
      );
    });

    filtradas.sort((a, b) => {
      const cmp =
        state.sortField === "nome"
          ? String(a.nome || "").localeCompare(String(b.nome || ""), "pt-BR", {
              sensitivity: "base",
            })
          : compararPortarias(a.numero_portaria, b.numero_portaria);
      return state.sortDir === "asc" ? cmp : -cmp;
    });

    atualizarIndicadoresOrdenacao();

    if (state.nomeacoes.length === 0) {
      els.resultCount.textContent = "";
      if (!state.atualizadoEm) {
        renderizarMensagem(
          "Aguardando primeira coleta do DOM/SC",
          "Execute o workflow 'Atualizar nomeações DOM/SC' na aba Actions do GitHub (ou rode o script Python localmente)."
        );
      } else {
        renderizarMensagem(
          "Nenhuma nomeação encontrada no período",
          "Quando novas portarias forem publicadas no DOM/SC, elas aparecerão automaticamente aqui."
        );
      }
      return;
    }

    if (filtradas.length === 0) {
      els.resultCount.textContent = `0 de ${state.nomeacoes.length}`;
      renderizarMensagem(
        "Nenhum resultado para sua busca",
        `Não encontramos portarias ou nomes contendo "${state.query}".`
      );
      return;
    }

    els.resultCount.textContent =
      filtradas.length === state.nomeacoes.length
        ? `${filtradas.length} registro${filtradas.length === 1 ? "" : "s"}`
        : `${filtradas.length} de ${state.nomeacoes.length}`;

    const fragment = document.createDocumentFragment();

    filtradas.forEach((item, index) => {
      const tr = document.createElement("tr");

      const tdIndex = document.createElement("td");
      tdIndex.className = "col-index";
      tdIndex.textContent = String(index + 1);

      const tdPortaria = document.createElement("td");
      tdPortaria.className = "col-portaria";
      const tag = document.createElement("span");
      tag.className = "portaria-tag";
      tag.textContent = item.numero_portaria || "—";
      tdPortaria.appendChild(tag);

      const tdNome = document.createElement("td");
      tdNome.className = "col-nome";
      tdNome.textContent = item.nome || "—";

      const tdLink = document.createElement("td");
      tdLink.className = "col-link";
      const href = urlSegura(item.link);
      if (href) {
        const a = document.createElement("a");
        a.className = "table-link";
        a.href = href;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = "Ver no DOM ↗";
        tdLink.appendChild(a);
      } else {
        const span = document.createElement("span");
        span.className = "muted";
        span.textContent = "—";
        tdLink.appendChild(span);
      }

      tr.appendChild(tdIndex);
      tr.appendChild(tdPortaria);
      tr.appendChild(tdNome);
      tr.appendChild(tdLink);
      fragment.appendChild(tr);
    });

    els.tableBody.innerHTML = "";
    els.tableBody.appendChild(fragment);
    els.statusBox.hidden = true;
    els.tableWrap.hidden = false;
  }

  async function carregarDados() {
    const cacheBuster = `?v=${Date.now()}`;

    try {
      const resp = await fetch(`./dados.json${cacheBuster}`, { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const dados = await resp.json();

      state.nomeacoes = Array.isArray(dados.nomeacoes) ? dados.nomeacoes : [];
      state.atualizadoEm = dados.atualizado_em || null;

      if (state.nomeacoes.length === 0) {
        try {
          const respCsvBackup = await fetch(
            `./nomeacoes_engenheiro_civil.csv${cacheBuster}`,
            { cache: "no-store" }
          );
          if (respCsvBackup.ok) {
            const csvBackup = parseCSV(await respCsvBackup.text());
            if (csvBackup.length > 0) {
              state.nomeacoes = csvBackup;
            }
          }
        } catch {
          // Mantém lista vazia se o CSV também não tiver registros
        }
      }

      els.statTotal.textContent = String(state.nomeacoes.length);
      if (dados.periodo_inicial && dados.periodo_final) {
        els.statPeriodo.textContent = `${dados.periodo_inicial} a ${dados.periodo_final}`;
      } else if (dados.periodo_inicial) {
        els.statPeriodo.textContent = `A partir de ${dados.periodo_inicial}`;
      } else {
        els.statPeriodo.textContent = "—";
      }
      els.statAtualizado.textContent = formatarDataHora(state.atualizadoEm);

      const urlBuscaSegura = urlSegura(dados.url_busca);
      if (urlBuscaSegura) {
        els.domLink.href = urlBuscaSegura;
      }

      renderizarTabela();
      return;
    } catch {
      // Fallback para o CSV caso dados.json não esteja disponível
    }

    try {
      const respCsv = await fetch(`./nomeacoes_engenheiro_civil.csv${cacheBuster}`, {
        cache: "no-store",
      });
      if (!respCsv.ok) throw new Error(`HTTP ${respCsv.status}`);
      const csvTexto = await respCsv.text();

      state.nomeacoes = parseCSV(csvTexto);
      state.atualizadoEm = "CSV local";
      els.statTotal.textContent = String(state.nomeacoes.length);
      els.statPeriodo.textContent = "—";
      els.statAtualizado.textContent = "Carregado do CSV";
      renderizarTabela();
    } catch {
      els.statTotal.textContent = "—";
      els.statPeriodo.textContent = "—";
      els.statAtualizado.textContent = "—";
      renderizarMensagem(
        "Não foi possível carregar os dados",
        "Verifique se os arquivos dados.json e nomeacoes_engenheiro_civil.csv estão na mesma pasta. Para testar localmente, use: python3 -m http.server"
      );
    }
  }

  els.searchInput.addEventListener("input", (event) => {
    state.query = event.target.value;
    renderizarTabela();
  });

  els.clearSearch.addEventListener("click", () => {
    state.query = "";
    els.searchInput.value = "";
    els.searchInput.focus();
    renderizarTabela();
  });

  els.sortButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const campo = btn.dataset.sort;
      if (state.sortField === campo) {
        state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
      } else {
        state.sortField = campo;
        state.sortDir = "asc";
      }
      renderizarTabela();
    });
  });

  carregarDados();
})();
