"""Formulários das telas de cadastro e do pedido."""
from decimal import Decimal

from django import forms
from django.contrib.auth.models import Group, User
from django.forms import inlineformset_factory
from django.utils import timezone

from .models import (
    Adicional, Avaliacao, Cargo, Categoria, Cliente, Combo, ComposicaoProduto, Cupom, Endereco, Entregador,
    FaixaTaxaEntrega, Fornecedor, Funcionario, HistoricoCargo, Ingrediente, ItemCombo, ItemPedido, Mesa,
    MovimentacaoEstoque, Pagamento, Pedido, Produto, Promocao, PromocaoProduto, TipoVariacao, UtilizacaoCupom,
    Variacao,
)

DATA = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


# ---------- Cadastros simples ----------

class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ["nome", "telefone", "email"]


EnderecosFormSet = inlineformset_factory(
    Cliente, Endereco, fields=["rua", "numero", "complemento", "bairro", "cidade", "principal"],
    extra=1, can_delete=True,
)


class MesaForm(forms.ModelForm):
    class Meta:
        model = Mesa
        fields = ["numero", "lugares"]


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ["nome"]


class FornecedorForm(forms.ModelForm):
    class Meta:
        model = Fornecedor
        fields = ["nome", "telefone", "email"]


class IngredienteForm(forms.ModelForm):
    class Meta:
        model = Ingrediente
        fields = ["nome", "unidade", "quantidade_estoque", "estoque_minimo", "fornecedor"]


class MovimentacaoForm(forms.ModelForm):
    class Meta:
        model = MovimentacaoEstoque
        fields = ["ingrediente", "tipo", "quantidade", "observacao"]

    def clean(self):
        dados = super().clean()
        ingrediente, quantidade = dados.get("ingrediente"), dados.get("quantidade")
        if quantidade is not None and quantidade <= 0:
            self.add_error("quantidade", "A quantidade deve ser maior que zero.")
        elif dados.get("tipo") == "saida" and ingrediente and quantidade > ingrediente.quantidade_estoque:
            self.add_error("quantidade", "Não há estoque suficiente para essa saída.")
        return dados


class AdicionalForm(forms.ModelForm):
    class Meta:
        model = Adicional
        fields = ["nome", "preco", "ingrediente", "quantidade_ingrediente"]


class TipoVariacaoForm(forms.ModelForm):
    class Meta:
        model = TipoVariacao
        fields = ["nome"]


class VariacaoForm(forms.ModelForm):
    class Meta:
        model = Variacao
        fields = ["produto", "tipo", "nome", "acrescimo"]


class ProdutoForm(forms.ModelForm):
    class Meta:
        model = Produto
        fields = ["nome", "categoria", "preco", "descricao", "imagem", "disponivel", "adicionais"]
        widgets = {"adicionais": forms.CheckboxSelectMultiple}


# Receita do produto, exibida embaixo do formulário do produto.
ComposicaoFormSet = inlineformset_factory(
    Produto, ComposicaoProduto, fields=["ingrediente", "quantidade"],
    extra=1, min_num=1, validate_min=True, can_delete=True,
)


class ComboForm(forms.ModelForm):
    class Meta:
        model = Combo
        fields = ["nome", "preco", "descricao", "disponivel"]


# Um combo precisa ter pelo menos dois produtos.
ItensComboFormSet = inlineformset_factory(
    Combo, ItemCombo, fields=["produto", "quantidade"], extra=0, min_num=2, validate_min=True, can_delete=True,
)


class CargoForm(forms.ModelForm):
    class Meta:
        model = Cargo
        fields = ["nome", "percentual_comissao"]


class FuncionarioForm(forms.ModelForm):
    login = forms.CharField(required=False, help_text="Usuário para entrar no sistema (opcional).")
    senha = forms.CharField(required=False, widget=forms.PasswordInput, help_text="Deixe vazio para manter a atual.")

    class Meta:
        model = Funcionario
        fields = ["nome", "cpf", "telefone", "ativo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.usuario:
            self.fields["login"].initial = self.instance.usuario.username

    def clean(self):
        dados = super().clean()
        login = dados.get("login")
        if login:
            outros = User.objects.filter(username=login)
            if self.instance.usuario:
                outros = outros.exclude(pk=self.instance.usuario.pk)
            if outros.exists():
                self.add_error("login", "Este usuário já existe.")
            if not self.instance.usuario and not dados.get("senha"):
                self.add_error("senha", "Informe uma senha para o novo usuário.")
        return dados

    def save(self, commit=True):
        funcionario = super().save(commit=False)
        login = self.cleaned_data.get("login")
        if login:
            usuario = funcionario.usuario or User()
            usuario.username = login
            usuario.is_active = funcionario.ativo
            if self.cleaned_data.get("senha"):
                usuario.set_password(self.cleaned_data["senha"])
            usuario.save()
            funcionario.usuario = usuario
        funcionario.save()
        return funcionario


CargosFormSet = inlineformset_factory(
    Funcionario, HistoricoCargo, fields=["cargo", "data_inicio", "data_fim"],
    extra=1, min_num=1, validate_min=True, can_delete=True,
    widgets={"data_inicio": DATA, "data_fim": DATA},
)


def atualizar_grupos(funcionario):
    """Coloca o usuário nos grupos dos cargos que ele exerce hoje.
    Os grupos (Gerente, Atendente, Cozinheiro, Entregador) definem o que ele pode acessar."""
    if funcionario.usuario:
        nomes = [cargo.nome for cargo in funcionario.cargos_atuais()] if funcionario.ativo else []
        funcionario.usuario.groups.set(Group.objects.filter(name__in=nomes))


class EntregadorForm(forms.ModelForm):
    class Meta:
        model = Entregador
        fields = ["funcionario", "veiculo", "placa"]


class FaixaTaxaForm(forms.ModelForm):
    class Meta:
        model = FaixaTaxaEntrega
        fields = ["distancia_maxima_km", "valor"]


class PromocaoForm(forms.ModelForm):
    class Meta:
        model = Promocao
        fields = ["nome", "data_inicio", "data_fim", "descricao"]
        widgets = {"data_inicio": DATA, "data_fim": DATA}


ProdutosPromocaoFormSet = inlineformset_factory(
    Promocao, PromocaoProduto, fields=["produto", "preco_promocional"],
    extra=1, min_num=1, validate_min=True, can_delete=True,
)


class CupomForm(forms.ModelForm):
    class Meta:
        model = Cupom
        fields = ["codigo", "tipo_desconto", "valor", "data_inicio", "data_fim", "ativo"]
        widgets = {"data_inicio": DATA, "data_fim": DATA}


class AvaliacaoForm(forms.ModelForm):
    class Meta:
        model = Avaliacao
        fields = ["nota", "comentario"]


# ---------- Pedido ----------

def funcionarios_com_cargo(nome_cargo):
    return Funcionario.objects.filter(
        ativo=True, historicocargo__cargo__nome=nome_cargo, historicocargo__data_fim__isnull=True
    ).distinct()


def taxa_pela_distancia(distancia):
    """Procura a faixa de taxa que atende a distância informada."""
    faixa = FaixaTaxaEntrega.objects.filter(distancia_maxima_km__gte=distancia).first()
    return faixa.valor if faixa else None


class PedidoForm(forms.ModelForm):
    # Campos extras: não são da tabela pedido, mas das tabelas entrega e utilizacao_cupom.
    endereco = forms.ModelChoiceField(Endereco.objects.select_related("cliente"), required=False, label="Endereço de entrega")
    entregador = forms.ModelChoiceField(Entregador.objects.all(), required=False)
    distancia_km = forms.DecimalField(label="Distância (km)", required=False, min_value=0)
    taxa_entrega = forms.DecimalField(label="Taxa de entrega", required=False, min_value=0,
                                      help_text="Se ficar vazia, é calculada pela distância.")
    cupom = forms.CharField(label="Cupom de desconto", required=False)

    class Meta:
        model = Pedido
        fields = ["tipo_atendimento", "modalidade", "atendente", "cliente", "mesa", "observacoes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["atendente"].queryset = funcionarios_com_cargo("Atendente")

    def clean(self):
        """Regras de negócio do pedido."""
        dados = super().clean()
        tipo = dados.get("tipo_atendimento")
        modalidade = dados.get("modalidade")
        cliente = dados.get("cliente")

        if modalidade == "local" and not dados.get("mesa"):
            self.add_error("mesa", "Consumo no local exige uma mesa.")
        if modalidade != "local":
            dados["mesa"] = None
        if (tipo == "aplicativo" or modalidade == "delivery") and not cliente:
            self.add_error("cliente", "Pedidos por aplicativo ou delivery exigem cliente cadastrado.")

        dados["taxa"] = Decimal("0")
        if modalidade == "delivery":
            endereco = dados.get("endereco")
            if not endereco:
                self.add_error("endereco", "Delivery exige um endereço.")
            elif cliente and endereco.cliente != cliente:
                self.add_error("endereco", "Este endereço não é do cliente escolhido.")
            if not dados.get("entregador"):
                self.add_error("entregador", "Delivery precisa de um entregador responsável.")
            taxa = dados.get("taxa_entrega")
            if taxa is None:
                taxa = taxa_pela_distancia(dados.get("distancia_km") or 0)
            if taxa is None:
                self.add_error("taxa_entrega", "Distância fora das faixas cadastradas. Informe a taxa.")
            else:
                dados["taxa"] = taxa

        codigo = dados.get("cupom", "").strip().upper()
        dados["cupom_obj"] = None
        if codigo:
            hoje = timezone.localdate()
            cupom = Cupom.objects.filter(codigo=codigo, ativo=True, data_inicio__lte=hoje, data_fim__gte=hoje).first()
            if not cupom:
                self.add_error("cupom", "Cupom inexistente, inativo ou fora da validade.")
            elif not cliente:
                self.add_error("cupom", "Escolha o cliente para usar um cupom.")
            elif UtilizacaoCupom.objects.filter(cupom=cupom, cliente=cliente).exists():
                self.add_error("cupom", "Este cliente já usou este cupom.")
            else:
                dados["cupom_obj"] = cupom
        return dados


class ItemForm(forms.ModelForm):
    variacoes = forms.ModelMultipleChoiceField(Variacao.objects.select_related("produto", "tipo"), required=False,
                                               label="Variações")
    adicionais = forms.ModelMultipleChoiceField(Adicional.objects.all(), required=False)

    class Meta:
        model = ItemPedido
        fields = ["produto", "combo", "quantidade", "variacoes", "adicionais", "observacao"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Produtos e combos indisponíveis não aparecem para novos pedidos.
        self.fields["produto"].queryset = Produto.objects.filter(disponivel=True)
        self.fields["combo"].queryset = Combo.objects.filter(disponivel=True)
        # Texto curto nas listas de escolha: "X-Bacon: Duplo (+R$ 8.00)".
        self.fields["variacoes"].label_from_instance = lambda v: f"{v.produto}: {v.nome} (+R$ {v.acrescimo})"
        self.fields["adicionais"].label_from_instance = lambda a: f"{a.nome} (+R$ {a.preco})"
        self.fields["variacoes"].widget.attrs["size"] = 3
        self.fields["adicionais"].widget.attrs["size"] = 3

    def clean(self):
        dados = super().clean()
        produto, combo = dados.get("produto"), dados.get("combo")
        variacoes, adicionais = dados.get("variacoes") or [], dados.get("adicionais") or []
        if bool(produto) == bool(combo):
            raise forms.ValidationError("Escolha um produto ou um combo (apenas um).")
        if combo and (variacoes or adicionais):
            raise forms.ValidationError("Variações e adicionais são só para produtos.")
        for variacao in variacoes:
            if variacao.produto != produto:
                raise forms.ValidationError(f"A variação {variacao.nome} não é do produto {produto}.")
        for adicional in adicionais:
            if not produto.adicionais.filter(pk=adicional.pk).exists():
                raise forms.ValidationError(f"{produto} não aceita o adicional {adicional.nome}.")
        # Preço de uma unidade: preço do produto (ou combo) + variações + adicionais.
        preco = produto.preco_atual() if produto else combo.preco
        preco += sum(v.acrescimo for v in variacoes) + sum(a.preco for a in adicionais)
        self.instance.preco_unitario = preco
        return dados


ItensFormSet = inlineformset_factory(
    Pedido, ItemPedido, form=ItemForm, extra=0, min_num=1, validate_min=True, can_delete=True,
)
PagamentosFormSet = inlineformset_factory(
    Pedido, Pagamento, fields=["forma", "valor"], extra=0, min_num=1, validate_min=True, can_delete=True,
)
