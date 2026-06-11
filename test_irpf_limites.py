"""
===================================================================
test_irpf_limites.py — Testes Automatizados com pytest
Análise de Valor Limite - Simulador IRPF Receita Federal
===================================================================
Execução:
    pytest test_irpf_limites.py -v
    pytest test_irpf_limites.py -v --html=relatorio_testes.html
===================================================================
"""

import pytest
from selenium_irpf import (
    calcular_irpf,
    identificar_faixa,
    AnalisadorIRPF,
    ResultadoSimulacao,
    FAIXAS_IRPF_2024,
    VALORES_LIMITE,
)


# ==============================================================
# FIXTURES
# ==============================================================
@pytest.fixture(scope="session")
def resultados_calculados():
    """Gera todos os resultados calculados localmente para reuso nos testes."""
    resultados = []
    for renda in VALORES_LIMITE:
        imposto, aliq = calcular_irpf(renda)
        faixa = identificar_faixa(renda)
        r = ResultadoSimulacao(
            renda=renda,
            imposto_esperado=imposto,
            aliquota_efetiva_esperada=aliq,
            imposto_coletado=imposto,
            aliquota_efetiva_coletada=aliq,
            faixa_tributaria=faixa,
            fonte="calculo_local",
        )
        resultados.append(r)
    return resultados


@pytest.fixture(scope="session")
def analisador(resultados_calculados):
    a = AnalisadorIRPF(resultados_calculados)
    a.analisar()
    return a


# ==============================================================
# GRUPO 1 — Testes de Faixa Isenta (R$ 0 a R$ 2.259,20)
# ==============================================================
class TestFaixaIsenta:
    def test_renda_zero_isento(self):
        """Renda zero deve gerar imposto zero."""
        imposto, aliq = calcular_irpf(0.00)
        assert imposto == 0.00
        assert aliq == 0.00

    def test_renda_um_centavo_isento(self):
        """Renda de R$ 1,00 deve ser isenta."""
        imposto, aliq = calcular_irpf(1.00)
        assert imposto == 0.00

    def test_valor_maximo_isento(self):
        """R$ 2.259,20 deve ser o último valor isento."""
        imposto, aliq = calcular_irpf(2259.20)
        assert imposto == 0.00
        assert aliq == 0.00

    def test_faixa_identificada_isenta(self):
        assert identificar_faixa(2259.20) == "Isenta (0%)"
        assert identificar_faixa(1000.00) == "Isenta (0%)"
        assert identificar_faixa(0.00) == "Isenta (0%)"


# ==============================================================
# GRUPO 2 — Transição Isenta → 7,5% (limite: R$ 2.259,20/21)
# ==============================================================
class TestTransicaoIsentaPara7p5:
    def test_abaixo_limite_isento(self):
        """R$ 2.259,19 ainda deve ser isento."""
        imposto, _ = calcular_irpf(2259.19)
        assert imposto == 0.00

    def test_no_limite_isento(self):
        """R$ 2.259,20 exatamente: isento."""
        imposto, _ = calcular_irpf(2259.20)
        assert imposto == 0.00

    def test_acima_limite_tributado(self):
        """
        🔍 DESCOBERTA DE BOUNDARY VALUE ANALYSIS:
        R$ 2.259,21 está NA faixa 7,5% MAS gera imposto = R$ 0,00 arredondado.
        Cálculo: 2259.21 × 7,5% − 169,44 = R$ 0,0008 → arredonda para R$ 0,00.
        O PRIMEIRO CENTAVO de imposto só aparece a partir de R$ 2.259,27.
        """
        imposto_2259_21, _ = calcular_irpf(2259.21)
        # Ainda arredonda para zero — comportamento correto da tabela progressiva
        assert imposto_2259_21 == 0.00, (
            "R$ 2.259,21 ainda gera imposto zero (arredondamento). "
            "Isso é comportamento esperado pela tabela progressiva."
        )

        # Primeiro valor que efetivamente gera R$ 0,01 de imposto
        imposto_2259_27, _ = calcular_irpf(2259.27)
        assert imposto_2259_27 >= 0.01, (
            f"R$ 2.259,27 deve gerar ao menos R$ 0,01 de imposto. Obtido: {imposto_2259_27}"
        )

    def test_faixa_apos_limite(self):
        assert identificar_faixa(2259.21) == "Faixa 1 (7,5%)"

    def test_calculo_7p5_correto(self):
        """Valida fórmula: renda * 7,5% - R$ 169,44."""
        renda = 2826.65
        imposto, _ = calcular_irpf(renda)
        esperado = round(renda * 0.075 - 169.44, 2)
        assert abs(imposto - esperado) <= 0.02


# ==============================================================
# GRUPO 3 — Transição 7,5% → 15% (limite: R$ 2.826,65/66)
# ==============================================================
class TestTransicao7p5Para15:
    def test_limite_superior_faixa1(self):
        """R$ 2.826,65: último valor da faixa 7,5%."""
        assert identificar_faixa(2826.65) == "Faixa 1 (7,5%)"

    def test_primeiro_valor_faixa2(self):
        """R$ 2.826,66: primeiro valor da faixa 15%."""
        assert identificar_faixa(2826.66) == "Faixa 2 (15%)"

    def test_imposto_continuo_na_transicao(self):
        """Imposto deve ser praticamente contínuo na transição (sem salto)."""
        imp_antes, _ = calcular_irpf(2826.65)
        imp_depois, _ = calcular_irpf(2826.66)
        salto = abs(imp_depois - imp_antes)
        assert salto < 1.00, f"Salto de imposto inesperado: R$ {salto:.2f}"

    def test_calculo_15_correto(self):
        """Valida fórmula: renda * 15% - R$ 381,44."""
        renda = 3751.05
        imposto, _ = calcular_irpf(renda)
        esperado = round(renda * 0.15 - 381.44, 2)
        assert abs(imposto - esperado) <= 0.02


# ==============================================================
# GRUPO 4 — Transição 15% → 22,5% (limite: R$ 3.751,05/06)
# ==============================================================
class TestTransicao15Para22p5:
    def test_limite_superior_faixa2(self):
        assert identificar_faixa(3751.05) == "Faixa 2 (15%)"

    def test_primeiro_valor_faixa3(self):
        assert identificar_faixa(3751.06) == "Faixa 3 (22,5%)"

    def test_imposto_continuo(self):
        imp_antes, _ = calcular_irpf(3751.05)
        imp_depois, _ = calcular_irpf(3751.06)
        assert abs(imp_depois - imp_antes) < 1.00

    def test_calculo_22p5_correto(self):
        renda = 4664.68
        imposto, _ = calcular_irpf(renda)
        esperado = round(renda * 0.225 - 662.77, 2)
        assert abs(imposto - esperado) <= 0.02


# ==============================================================
# GRUPO 5 — Transição 22,5% → 27,5% (limite: R$ 4.664,68/69)
# ==============================================================
class TestTransicao22p5Para27p5:
    def test_limite_superior_faixa3(self):
        assert identificar_faixa(4664.68) == "Faixa 3 (22,5%)"

    def test_primeiro_valor_faixa4(self):
        assert identificar_faixa(4664.69) == "Faixa 4 (27,5%)"

    def test_imposto_continuo(self):
        imp_antes, _ = calcular_irpf(4664.68)
        imp_depois, _ = calcular_irpf(4664.69)
        assert abs(imp_depois - imp_antes) < 1.00

    def test_calculo_27p5_correto(self):
        renda = 10000.00
        imposto, _ = calcular_irpf(renda)
        esperado = round(renda * 0.275 - 896.00, 2)
        assert abs(imposto - esperado) <= 0.02


# ==============================================================
# GRUPO 6 — Progressividade e Consistência Global
# ==============================================================
class TestProgressividadeGlobal:
    def test_aliquota_efetiva_crescente(self):
        """Alíquota efetiva deve ser monotonicamente não-decrescente."""
        rendas = [1000, 2259.20, 2259.21, 2826.65, 3000, 3751.05, 4000, 4664.68, 5000, 10000, 20000]
        aliq_ant = -1
        for renda in rendas:
            _, aliq = calcular_irpf(renda)
            assert aliq >= aliq_ant - 0.001, (
                f"Alíquota decresceu em R$ {renda}: {aliq:.4f}% < {aliq_ant:.4f}%"
            )
            aliq_ant = aliq

    def test_imposto_crescente(self):
        """Imposto deve crescer com a renda."""
        rendas = [2259.21, 2826.65, 3000, 4000, 5000, 10000]
        imp_ant = -1
        for renda in rendas:
            imp, _ = calcular_irpf(renda)
            assert imp >= imp_ant, f"Imposto regrediu em R$ {renda}"
            imp_ant = imp

    def test_aliquota_efetiva_nunca_supera_nominal(self):
        """Alíquota efetiva jamais pode superar a alíquota nominal máxima (27,5%)."""
        for renda in [5000, 10000, 50000, 100000]:
            _, aliq = calcular_irpf(renda)
            assert aliq <= 27.5 + 0.01, (
                f"Alíquota efetiva {aliq:.2f}% > 27,5% para renda R$ {renda:.2f}"
            )

    def test_imposto_nao_negativo(self):
        """Imposto deve ser sempre ≥ 0."""
        for renda in VALORES_LIMITE:
            imp, _ = calcular_irpf(renda)
            assert imp >= 0.00, f"Imposto negativo para R$ {renda}: {imp}"


# ==============================================================
# GRUPO 7 — Análise de IA: Mudanças de Faixa
# ==============================================================
class TestAnalisadorIA:
    def test_detecta_4_mudancas_de_faixa(self, analisador):
        """A análise deve detectar exatamente 4 transições de faixa."""
        assert analisador.mudancas_faixa is not None
        assert len(analisador.mudancas_faixa) == 4, (
            f"Esperado 4 mudanças de faixa, detectado {len(analisador.mudancas_faixa)}: "
            f"{analisador.mudancas_faixa}"
        )

    def test_sem_anomalias(self, analisador):
        """Não deve haver anomalias nos cálculos locais."""
        assert len(analisador.anomalias) == 0, (
            f"Anomalias detectadas:\n" + "\n".join(analisador.anomalias)
        )

    def test_relatorio_gerado(self, analisador):
        """O relatório deve conter os campos esperados."""
        campos = ["total_casos", "passaram", "anomalias_detectadas", "mudancas_faixa_detectadas"]
        for campo in campos:
            assert campo in analisador.relatorio

    def test_taxa_sucesso_100_percent(self, analisador):
        """Todos os casos calculados localmente devem passar."""
        assert analisador.relatorio["falharam"] == 0

    def test_primeira_mudanca_isenta_para_7p5(self, analisador):
        """Primeira transição deve ser de Isenta → Faixa 1 (7,5%)."""
        primeira = analisador.mudancas_faixa[0]
        assert "Isenta" in primeira["de"]
        assert "7,5%" in primeira["para"]

    def test_ultima_mudanca_22p5_para_27p5(self, analisador):
        """Última transição deve ser de Faixa 3 (22,5%) → Faixa 4 (27,5%)."""
        ultima = analisador.mudancas_faixa[-1]
        assert "22,5%" in ultima["de"]
        assert "27,5%" in ultima["para"]


# ==============================================================
# GRUPO 8 — Valores Específicos com Resultado Conhecido
# ==============================================================
@pytest.mark.parametrize("renda,imposto_esperado,aliq_esperada", [
    (2259.20,  0.00,   0.00),
    (2826.65,  42.56,  1.51),
    (3751.05, 181.22,  4.83),
    (4664.68, 386.78,  8.29),
    (5000.00, 479.00,  9.58),
    (10000.00, 1854.00, 18.54),
    (20000.00, 4604.00, 23.02),
])
def test_valores_conhecidos(renda, imposto_esperado, aliq_esperada):
    """Valida resultados para valores com resposta conhecida."""
    imposto, aliq = calcular_irpf(renda)
    assert abs(imposto - imposto_esperado) <= 0.02, (
        f"Imposto incorreto para R$ {renda}: esperado {imposto_esperado}, obtido {imposto}"
    )
    assert abs(aliq - aliq_esperada) <= 0.05, (
        f"Alíquota incorreta para R$ {renda}: esperada {aliq_esperada}%, obtida {aliq:.2f}%"
    )
