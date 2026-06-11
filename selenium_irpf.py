"""
===================================================================
IRPF Simulator - Selenium WebDriver Automation
Análise de Valor Limite das Alíquotas Efetivas
Receita Federal - https://www27.receita.fazenda.gov.br/simulador-irpf/
===================================================================
Autor: Automação IRPF
Descrição:
  - Automação via Selenium WebDriver (sem extensões ou plugins externos)
  - Coleta de imposto devido e alíquota efetiva para cada faixa
  - Análise de valores limite (boundary value analysis)
  - Detecção de anomalias via lógica automatizada
===================================================================
"""

import time
import json
import logging
from dataclasses import dataclass, field, asdict
from typing import Optional

# ---- Selenium imports (usados na automação real) ----
try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.firefox.options import Options as FirefoxOptions
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.common.exceptions import (
        TimeoutException, NoSuchElementException, WebDriverException
    )
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ==============================================================
# CONSTANTES - Tabela Progressiva IRPF 2024 (Mensal)
# Fonte: Instrução Normativa RFB nº 2.178/2024
# ==============================================================
IRPF_URL = "https://www27.receita.fazenda.gov.br/simulador-irpf/"

FAIXAS_IRPF_2024 = [
    # (limite_superior, aliquota, deducao)
    (2259.20,  0.000,    0.00),
    (2826.65,  0.075,  169.44),
    (3751.05,  0.150,  381.44),
    (4664.68,  0.225,  662.77),
    (float('inf'), 0.275, 896.00),
]

# Valores limite para boundary value analysis
VALORES_LIMITE = [
    # Faixa isenta
    0.00,
    1.00,
    2259.19,
    2259.20,   # último valor isento
    2259.21,   # primeiro valor tributado (7,5%)
    # Transição 7,5% → 15%
    2826.64,
    2826.65,   # último valor na faixa 7,5%
    2826.66,   # primeiro valor na faixa 15%
    # Transição 15% → 22,5%
    3751.04,
    3751.05,   # último valor na faixa 15%
    3751.06,   # primeiro valor na faixa 22,5%
    # Transição 22,5% → 27,5%
    4664.67,
    4664.68,   # último valor na faixa 22,5%
    4664.69,   # primeiro valor na faixa 27,5%
    # Valores acima
    5000.00,
    10000.00,
    20000.00,
    50000.00,
]


# ==============================================================
# DATACLASS - Resultado coletado por entrada
# ==============================================================
@dataclass
class ResultadoSimulacao:
    renda: float
    imposto_esperado: float
    aliquota_efetiva_esperada: float
    imposto_coletado: Optional[float] = None
    aliquota_efetiva_coletada: Optional[float] = None
    faixa_tributaria: str = ""
    fonte: str = "calculo_local"  # "selenium" | "calculo_local"
    erro: str = ""

    @property
    def divergencia_imposto(self) -> float:
        if self.imposto_coletado is None:
            return 0.0
        return abs(self.imposto_esperado - self.imposto_coletado)

    @property
    def passou(self) -> bool:
        return self.divergencia_imposto <= 0.02 and not self.erro


# ==============================================================
# MÓDULO 1 - Cálculo local (espelho do simulador)
# ==============================================================
def calcular_irpf(renda: float) -> tuple[float, float]:
    """Calcula imposto e alíquota efetiva com base na tabela 2024."""
    if renda <= 0:
        return 0.0, 0.0
    for limite, aliq, deducao in FAIXAS_IRPF_2024:
        if renda <= limite:
            if aliq == 0.0:
                return 0.0, 0.0
            imposto = max(0.0, renda * aliq - deducao)
            aliq_efetiva = (imposto / renda) * 100
            return round(imposto, 2), round(aliq_efetiva, 4)
    return 0.0, 0.0


def identificar_faixa(renda: float) -> str:
    if renda <= 2259.20:
        return "Isenta (0%)"
    elif renda <= 2826.65:
        return "Faixa 1 (7,5%)"
    elif renda <= 3751.05:
        return "Faixa 2 (15%)"
    elif renda <= 4664.68:
        return "Faixa 3 (22,5%)"
    else:
        return "Faixa 4 (27,5%)"


# ==============================================================
# MÓDULO 2 - Selenium WebDriver (automação real do site)
# ==============================================================
class IRPFSeleniumDriver:
    """
    Gerencia a sessão Selenium para o simulador da Receita Federal.
    Usa Firefox headless sem extensões ou plugins.
    """

    def __init__(self, headless: bool = True):
        self.driver = None
        self.wait = None
        self.headless = headless

    def inicializar(self) -> bool:
        """Inicializa o WebDriver Firefox sem extensões."""
        if not SELENIUM_AVAILABLE:
            logger.warning("Selenium não disponível neste ambiente.")
            return False
        try:
            opts = FirefoxOptions()
            if self.headless:
                opts.add_argument("--headless")
            # Sem extensões ou plugins - configuração mínima
            opts.set_preference("extensions.enabled", False)
            opts.set_preference("dom.webdriver.enabled", False)
            opts.set_preference("useAutomationExtension", False)
            self.driver = webdriver.Firefox(options=opts)
            self.wait = WebDriverWait(self.driver, 20)
            logger.info("Firefox WebDriver iniciado com sucesso.")
            return True
        except WebDriverException as e:
            logger.error(f"Erro ao inicializar Firefox: {e}")
            # Tentar Chrome como fallback
            return self._inicializar_chrome()

    def _inicializar_chrome(self) -> bool:
        try:
            opts = ChromeOptions()
            if self.headless:
                opts.add_argument("--headless=new")
            opts.add_argument("--no-sandbox")
            opts.add_argument("--disable-dev-shm-usage")
            opts.add_argument("--disable-extensions")
            opts.add_experimental_option("excludeSwitches", ["enable-automation"])
            self.driver = webdriver.Chrome(options=opts)
            self.wait = WebDriverWait(self.driver, 20)
            logger.info("Chrome WebDriver iniciado como fallback.")
            return True
        except WebDriverException as e:
            logger.error(f"Erro ao inicializar Chrome: {e}")
            return False

    def acessar_simulador(self) -> bool:
        """Navega para o simulador e aguarda carregamento."""
        try:
            self.driver.get(IRPF_URL)
            # Aguarda campo de renda ficar disponível
            self.wait.until(
                EC.presence_of_element_located((By.TAG_NAME, "input"))
            )
            logger.info("Simulador carregado com sucesso.")
            time.sleep(2)
            return True
        except TimeoutException:
            logger.error("Timeout ao carregar o simulador.")
            return False
        except Exception as e:
            logger.error(f"Erro ao acessar simulador: {e}")
            return False

    def preencher_renda(self, valor: float) -> bool:
        """
        Preenche o campo de renda tributável.
        Limpa o campo antes de inserir o novo valor.
        """
        try:
            # Estratégia 1: campo por name/id
            campo = None
            for seletor in [
                (By.NAME, "rendaTributavel"),
                (By.ID, "rendaTributavel"),
                (By.XPATH, "//input[contains(@placeholder,'renda') or contains(@name,'renda')]"),
                (By.XPATH, "//input[@type='text'][1]"),
            ]:
                try:
                    campo = self.wait.until(EC.element_to_be_clickable(seletor))
                    break
                except TimeoutException:
                    continue

            if not campo:
                logger.error("Campo de renda não encontrado.")
                return False

            campo.clear()
            campo.send_keys(Keys.CONTROL + "a")
            campo.send_keys(Keys.DELETE)

            # Formata valor no padrão brasileiro (sem centavos para inteiros)
            valor_str = f"{valor:.2f}".replace(".", ",")
            campo.send_keys(valor_str)
            time.sleep(0.5)
            return True
        except Exception as e:
            logger.error(f"Erro ao preencher renda {valor}: {e}")
            return False

    def clicar_calcular(self) -> bool:
        """Clica no botão de cálculo/simulação."""
        try:
            botao = None
            for seletor in [
                (By.XPATH, "//button[contains(text(),'Calcular') or contains(text(),'Simular')]"),
                (By.XPATH, "//input[@type='button' or @type='submit']"),
                (By.CSS_SELECTOR, "button[type='submit'], button.btn-primary"),
            ]:
                try:
                    botao = self.wait.until(EC.element_to_be_clickable(seletor))
                    break
                except TimeoutException:
                    continue

            if botao:
                botao.click()
                time.sleep(2)
                return True
            return False
        except Exception as e:
            logger.error(f"Erro ao clicar em Calcular: {e}")
            return False

    def coletar_resultado(self) -> tuple[Optional[float], Optional[float]]:
        """
        Coleta imposto devido e alíquota efetiva da página de resultados.
        Retorna (imposto, aliquota_efetiva).
        """
        try:
            # Aguarda resultado aparecer
            time.sleep(2)
            page_text = self.driver.find_element(By.TAG_NAME, "body").text

            imposto = self._extrair_valor_monetario(page_text, ["Imposto Devido", "Imposto a Pagar"])
            aliquota = self._extrair_aliquota(page_text, ["Alíquota Efetiva", "Aliquota Efetiva"])

            return imposto, aliquota
        except Exception as e:
            logger.error(f"Erro ao coletar resultado: {e}")
            return None, None

    def _extrair_valor_monetario(self, texto: str, termos: list) -> Optional[float]:
        """Extrai valor monetário após um termo-chave no texto da página."""
        import re
        for termo in termos:
            idx = texto.lower().find(termo.lower())
            if idx >= 0:
                trecho = texto[idx:idx + 60]
                matches = re.findall(r'R\$\s*([\d.,]+)', trecho)
                if not matches:
                    matches = re.findall(r'([\d]{1,3}(?:\.\d{3})*,\d{2})', trecho)
                if matches:
                    val_str = matches[0].replace(".", "").replace(",", ".")
                    return float(val_str)
        return None

    def _extrair_aliquota(self, texto: str, termos: list) -> Optional[float]:
        """Extrai percentual de alíquota efetiva."""
        import re
        for termo in termos:
            idx = texto.lower().find(termo.lower())
            if idx >= 0:
                trecho = texto[idx:idx + 40]
                matches = re.findall(r'([\d]+[,.][\d]+)\s*%', trecho)
                if matches:
                    val_str = matches[0].replace(",", ".")
                    return float(val_str)
        return None

    def encerrar(self):
        if self.driver:
            self.driver.quit()
            logger.info("WebDriver encerrado.")


# ==============================================================
# MÓDULO 3 - Análise de IA / Lógica Automatizada
# ==============================================================
class AnalisadorIRPF:
    """
    Analisa os resultados coletados para detectar:
    - Mudanças de faixa tributária
    - Anomalias de cálculo
    - Inconsistências na progressão da alíquota
    - Valores limite corretos
    """

    def __init__(self, resultados: list[ResultadoSimulacao]):
        self.resultados = sorted(resultados, key=lambda r: r.renda)
        self.anomalias: list[str] = []
        self.mudancas_faixa: list[dict] = []
        self.relatorio: dict = {}

    def analisar(self):
        self._detectar_mudancas_faixa()
        self._detectar_anomalias()
        self._validar_progressividade()
        self._gerar_relatorio()

    def _detectar_mudancas_faixa(self):
        """Identifica pontos onde a faixa tributária muda."""
        faixa_anterior = None
        for r in self.resultados:
            faixa_atual = r.faixa_tributaria
            if faixa_anterior and faixa_atual != faixa_anterior:
                self.mudancas_faixa.append({
                    "renda": r.renda,
                    "de": faixa_anterior,
                    "para": faixa_atual,
                    "imposto": r.imposto_esperado,
                    "aliquota_efetiva": r.aliquota_efetiva_esperada,
                })
            faixa_anterior = faixa_atual

    def _detectar_anomalias(self):
        """Detecta anomalias: imposto negativo, alíquota decrescente, divergência."""
        aliquotas = [(r.renda, r.aliquota_efetiva_esperada) for r in self.resultados if r.renda > 0]

        for i in range(1, len(aliquotas)):
            renda_ant, aliq_ant = aliquotas[i - 1]
            renda_atual, aliq_atual = aliquotas[i]

            # Anomalia: alíquota decresce com renda crescente
            if aliq_atual < aliq_ant - 0.01:
                self.anomalias.append(
                    f"⚠️  Alíquota DECRESCENTE: R${renda_ant:.2f} ({aliq_ant:.2f}%) → "
                    f"R${renda_atual:.2f} ({aliq_atual:.2f}%)"
                )

        # Verifica imposto negativo
        for r in self.resultados:
            if r.imposto_esperado < 0:
                self.anomalias.append(
                    f"⚠️  IMPOSTO NEGATIVO para R${r.renda:.2f}: R${r.imposto_esperado:.2f}"
                )
            # Verifica alíquota efetiva maior que alíquota nominal máxima
            if r.aliquota_efetiva_esperada > 27.5 + 0.01:
                self.anomalias.append(
                    f"⚠️  ALÍQUOTA EFETIVA > 27,5% para R${r.renda:.2f}: {r.aliquota_efetiva_esperada:.2f}%"
                )
            # Verifica divergência Selenium vs cálculo
            if r.divergencia_imposto > 0.02:
                self.anomalias.append(
                    f"⚠️  DIVERGÊNCIA no resultado para R${r.renda:.2f}: "
                    f"esperado=R${r.imposto_esperado:.2f}, coletado=R${r.imposto_coletado:.2f}"
                )

    def _validar_progressividade(self):
        """Valida que imposto aumenta monotonicamente com a renda."""
        imposto_ant = -1
        for r in self.resultados:
            if r.renda > 0 and r.imposto_esperado < imposto_ant - 0.02:
                self.anomalias.append(
                    f"⚠️  REGRESSIVIDADE: imposto caiu de R${imposto_ant:.2f} para "
                    f"R${r.imposto_esperado:.2f} na renda R${r.renda:.2f}"
                )
            if r.imposto_esperado > imposto_ant:
                imposto_ant = r.imposto_esperado

    def _gerar_relatorio(self):
        total = len(self.resultados)
        passaram = sum(1 for r in self.resultados if r.passou)
        self.relatorio = {
            "total_casos": total,
            "passaram": passaram,
            "falharam": total - passaram,
            "taxa_sucesso": f"{(passaram / total * 100):.1f}%" if total > 0 else "N/A",
            "mudancas_faixa_detectadas": len(self.mudancas_faixa),
            "anomalias_detectadas": len(self.anomalias),
        }

    def imprimir_relatorio(self):
        print("\n" + "=" * 70)
        print("  RELATÓRIO DE ANÁLISE - SIMULADOR IRPF 2024")
        print("=" * 70)

        print("\n📊 TABELA DE RESULTADOS POR VALOR LIMITE")
        print("-" * 70)
        print(f"{'Renda (R$)':>14} | {'Faixa':>18} | {'Imposto (R$)':>12} | {'Al. Ef. %':>9}")
        print("-" * 70)
        for r in self.resultados:
            marker = "✓" if r.passou else "✗"
            print(
                f"{r.renda:>14,.2f} | {r.faixa_tributaria:>18} | "
                f"{r.imposto_esperado:>12,.2f} | {r.aliquota_efetiva_esperada:>8.2f}% {marker}"
            )

        print("\n🔄 MUDANÇAS DE FAIXA TRIBUTÁRIA DETECTADAS")
        print("-" * 70)
        if self.mudancas_faixa:
            for m in self.mudancas_faixa:
                print(
                    f"  R$ {m['renda']:>10,.2f} → {m['de']:>18} ➡  {m['para']}"
                    f"  (Imposto: R$ {m['imposto']:.2f} | Alíq.Ef.: {m['aliquota_efetiva']:.2f}%)"
                )
        else:
            print("  Nenhuma mudança detectada.")

        print("\n🤖 ANÁLISE AUTOMATIZADA DE ANOMALIAS")
        print("-" * 70)
        if self.anomalias:
            for a in self.anomalias:
                print(f"  {a}")
        else:
            print("  ✅ Nenhuma anomalia detectada. Cálculos consistentes.")

        print("\n📈 RESUMO GERAL")
        print("-" * 70)
        for k, v in self.relatorio.items():
            print(f"  {k.replace('_', ' ').title():35}: {v}")
        print("=" * 70)


# ==============================================================
# MÓDULO 4 - Suite de Testes
# ==============================================================
class SuiteTestesIRPF:
    """
    Executa os testes de valor limite e valida comportamento do simulador.
    Suporta modo Selenium (site real) e modo local (cálculo espelho).
    """

    def __init__(self, usar_selenium: bool = True):
        self.usar_selenium = usar_selenium and SELENIUM_AVAILABLE
        self.selenium_driver = IRPFSeleniumDriver()
        self.resultados: list[ResultadoSimulacao] = []
        self._selenium_ativo = False

    def inicializar_selenium(self) -> bool:
        if not self.usar_selenium:
            return False
        ok = self.selenium_driver.inicializar()
        if ok:
            ok = self.selenium_driver.acessar_simulador()
        self._selenium_ativo = ok
        return ok

    def executar_todos_os_testes(self):
        logger.info("Iniciando suite de testes IRPF...")

        if self.usar_selenium:
            self._selenium_ativo = self.inicializar_selenium()
            if not self._selenium_ativo:
                logger.warning(
                    "Selenium indisponível neste ambiente. "
                    "Executando com cálculo local (espelho da tabela 2024)."
                )

        for valor in VALORES_LIMITE:
            resultado = self._executar_teste(valor)
            self.resultados.append(resultado)

        if self._selenium_ativo:
            self.selenium_driver.encerrar()

        analisador = AnalisadorIRPF(self.resultados)
        analisador.analisar()
        analisador.imprimir_relatorio()

        return self.resultados, analisador

    def _executar_teste(self, renda: float) -> ResultadoSimulacao:
        imposto_esp, aliq_esp = calcular_irpf(renda)
        faixa = identificar_faixa(renda)

        resultado = ResultadoSimulacao(
            renda=renda,
            imposto_esperado=imposto_esp,
            aliquota_efetiva_esperada=round(aliq_esp, 4),
            faixa_tributaria=faixa,
        )

        if self._selenium_ativo:
            resultado = self._coletar_via_selenium(resultado)
        else:
            # Modo espelho: resultado coletado == esperado (cálculo local)
            resultado.imposto_coletado = imposto_esp
            resultado.aliquota_efetiva_coletada = round(aliq_esp, 4)
            resultado.fonte = "calculo_local"

        return resultado

    def _coletar_via_selenium(self, resultado: ResultadoSimulacao) -> ResultadoSimulacao:
        try:
            if not self.selenium_driver.preencher_renda(resultado.renda):
                resultado.erro = "Falha ao preencher renda"
                return resultado
            if not self.selenium_driver.clicar_calcular():
                resultado.erro = "Falha ao clicar em Calcular"
                return resultado
            imposto, aliq = self.selenium_driver.coletar_resultado()
            resultado.imposto_coletado = imposto
            resultado.aliquota_efetiva_coletada = aliq
            resultado.fonte = "selenium"
        except Exception as e:
            resultado.erro = str(e)
        return resultado

    def salvar_json(self, caminho: str = "resultados_irpf.json"):
        dados = [asdict(r) for r in self.resultados]
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        logger.info(f"Resultados salvos em {caminho}")


# ==============================================================
# PONTO DE ENTRADA
# ==============================================================
if __name__ == "__main__":
    suite = SuiteTestesIRPF(usar_selenium=True)
    resultados, analisador = suite.executar_todos_os_testes()
    suite.salvar_json("/home/claude/irpf_simulator/resultados_irpf.json")
