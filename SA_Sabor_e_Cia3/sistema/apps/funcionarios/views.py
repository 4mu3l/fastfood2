from django.core.exceptions import ValidationError

from apps.core.crud import Coluna, Crud

from .forms import CargoForm, FuncionarioForm, HistoricoCargoFormSet
from .models import Cargo, Funcionario
from .services import sincronizar_perfis


class CargoCrud(Crud):
    model = Cargo
    form_class = CargoForm
    namespace = "funcionarios"
    nome = "cargo"
    prefixo = "cargos/"
    titulo = "Cargos"
    singular = "cargo"
    icone = "briefcase"
    descricao = "Funções da equipe, perfil de acesso e comissão."
    busca = ("nome",)
    colunas = (
        Coluna("Cargo", "nome", "forte"),
        Coluna("Perfil de acesso", "get_perfil_display"),
        Coluna("Comissão", lambda c: f"{c.percentual_comissao} %".replace(".", ",")),
        Coluna("Descrição", lambda c: c.descricao or "—"),
    )


class FuncionarioCrud(Crud):
    model = Funcionario
    form_class = FuncionarioForm
    namespace = "funcionarios"
    nome = "funcionario"
    prefixo = "funcionarios/"
    titulo = "Funcionários"
    singular = "funcionário"
    icone = "id-card"
    descricao = "Equipe, acessos e períodos em cada cargo."
    busca = ("nome", "cpf", "telefone")
    select_related = ("usuario",)
    template_detalhe = "funcionarios/detalhe.html"
    formsets = (
        ("cargos", "Cargos e períodos", HistoricoCargoFormSet,
         "Um funcionário pode acumular cargos. Deixe o término vazio para o período atual."),
    )
    colunas = (
        Coluna("Nome", "nome", "forte"),
        Coluna("Cargos vigentes", "cargos_texto"),
        Coluna("Telefone", "telefone"),
        Coluna("Usuário", lambda f: f.usuario.username if f.usuario_id else "Sem acesso"),
        Coluna("Admissão", "data_admissao", "data"),
        Coluna("Ativo", "ativo", "bool"),
    )

    @classmethod
    def salvar(cls, request, form, formsets):
        funcionario = super().salvar(request, form, formsets)
        sincronizar_perfis(funcionario)
        return funcionario

    @classmethod
    def excluir(cls, request, funcionario):
        if funcionario.pedidos_atendidos.exists():
            raise ValidationError("Este funcionário tem pedidos registrados. Desative-o para preservar o histórico.")
        usuario = funcionario.usuario
        funcionario.delete()
        if usuario and not usuario.is_superuser:
            usuario.is_active = False
            usuario.save(update_fields=["is_active"])

    @classmethod
    def contexto_detalhe(cls, request, funcionario):
        return {
            "historico": funcionario.historico_cargos.select_related("cargo"),
            "pedidos": funcionario.pedidos_atendidos.select_related("cliente")[:15],
        }
