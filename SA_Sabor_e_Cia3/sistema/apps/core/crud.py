"""CRUD declarativo: cada cadastro descreve colunas, busca e formulário em uma
classe, e as telas, permissões e rotas são geradas aqui, sem repetição."""
from dataclasses import dataclass
from typing import Any, Callable

from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, Q, RestrictedError
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView


def mensagens_de_erro(erro) -> list[str]:
    if isinstance(erro, ValidationError):
        return list(erro.messages)
    if isinstance(erro, (ProtectedError, RestrictedError)):
        return ["Este registro está vinculado a outros dados e não pode ser excluído."]
    if isinstance(erro, IntegrityError):
        return ["A operação viola uma regra de integridade do banco de dados."]
    return [str(erro)]


@dataclass(frozen=True)
class Coluna:
    titulo: str
    campo: str | Callable[[Any], Any]
    tipo: str = "texto"  # texto, forte, moeda, quantidade, bool, data, datahora, badge, imagem


@dataclass(frozen=True)
class Filtro:
    parametro: str
    titulo: str
    lookup: str
    opcoes: Callable[[], list]


def resolver_campo(objeto, campo):
    if callable(campo):
        return campo(objeto)
    valor = objeto
    for parte in campo.split("__"):
        if valor is None:
            return None
        valor = getattr(valor, parte)
        if callable(valor) and not hasattr(valor, "all"):
            valor = valor()
    return valor


class Crud:
    model = None
    form_class = None
    namespace = ""
    nome = ""
    titulo = ""
    singular = ""
    icone = "list"
    descricao = ""
    colunas: tuple = ()
    busca: tuple = ()
    filtros: tuple = ()
    ordenacao: tuple = ()
    select_related: tuple = ()
    prefetch_related: tuple = ()
    formsets: tuple = ()  # (prefixo, título, classe do formset, ajuda)
    template_lista = "crud/lista.html"
    template_form = "crud/form.html"
    template_detalhe = None
    permite_criar = True
    permite_editar = True
    permite_excluir = True
    url_novo = None
    por_pagina = 15

    @classmethod
    def url(cls, acao, *args):
        return reverse(f"{cls.namespace}:{cls.nome}_{acao}", args=args)

    @classmethod
    def consulta(cls, request):
        consulta = cls.model._default_manager.all()
        if cls.select_related:
            consulta = consulta.select_related(*cls.select_related)
        if cls.prefetch_related:
            consulta = consulta.prefetch_related(*cls.prefetch_related)
        return consulta.order_by(*cls.ordenacao) if cls.ordenacao else consulta

    @classmethod
    def link_detalhe(cls, objeto):
        return cls.url("detalhe", objeto.pk) if cls.template_detalhe else None

    @classmethod
    def pode_editar(cls, objeto):
        return cls.permite_editar

    @classmethod
    def pode_excluir(cls, objeto):
        return cls.permite_excluir

    @classmethod
    def form_kwargs(cls, request):
        return {}

    @classmethod
    def salvar(cls, request, form, formsets):
        objeto = form.save()
        for _, formset in formsets:
            formset.instance = objeto
            formset.save()
        return objeto

    @classmethod
    def excluir(cls, request, objeto):
        objeto.delete()

    @classmethod
    def contexto_detalhe(cls, request, objeto):
        return {}

    @classmethod
    def urls(cls):
        rotas = [path(f"{cls.rota()}", ListaView.as_view(crud=cls), name=f"{cls.nome}_lista")]
        if cls.permite_criar and not cls.url_novo:
            rotas.append(path(f"{cls.rota()}novo/", CriarView.as_view(crud=cls), name=f"{cls.nome}_novo"))
        if cls.template_detalhe:
            rotas.append(path(f"{cls.rota()}<int:pk>/", DetalheView.as_view(crud=cls), name=f"{cls.nome}_detalhe"))
        if cls.permite_editar:
            rotas.append(path(f"{cls.rota()}<int:pk>/editar/", EditarView.as_view(crud=cls), name=f"{cls.nome}_editar"))
        if cls.permite_excluir:
            rotas.append(
                path(f"{cls.rota()}<int:pk>/excluir/", ExcluirView.as_view(crud=cls), name=f"{cls.nome}_excluir")
            )
        return rotas

    @classmethod
    def rota(cls):
        return getattr(cls, "prefixo", f"{cls.nome}s/")


class CrudMixin(PermissionRequiredMixin):
    crud = None
    acao = "view"

    def get_permission_required(self):
        meta = self.crud.model._meta
        return [f"{meta.app_label}.{self.acao}_{meta.model_name}"]

    def get_queryset(self):
        return self.crud.consulta(self.request)

    def _pode(self, acao):
        meta = self.crud.model._meta
        return self.request.user.has_perm(f"{meta.app_label}.{acao}_{meta.model_name}")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        crud = self.crud
        url_novo = None
        if crud.permite_criar and self._pode("add"):
            url_novo = reverse(crud.url_novo) if crud.url_novo else crud.url("novo")
        contexto.update(
            crud=crud, titulo_pagina=crud.titulo, url_lista=crud.url("lista"), url_novo=url_novo,
            nome_singular=crud.singular,
        )
        return contexto


class ListaView(CrudMixin, ListView):
    context_object_name = "objetos"

    def get_template_names(self):
        return [self.crud.template_lista]

    def get_paginate_by(self, queryset):
        return self.crud.por_pagina

    def get_queryset(self):
        consulta = super().get_queryset()
        termo = self.request.GET.get("q", "").strip()
        if termo and self.crud.busca:
            condicao = Q()
            for campo in self.crud.busca:
                condicao |= Q(**{f"{campo}__icontains": termo})
            consulta = consulta.filter(condicao).distinct()
        for filtro in self.crud.filtros:
            valor = self.request.GET.get(filtro.parametro)
            if valor:
                try:
                    consulta = consulta.filter(**{filtro.lookup: valor})
                except (ValueError, ValidationError):
                    continue
        return consulta

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        crud = self.crud
        pode_editar = crud.permite_editar and self._pode("change")
        pode_excluir = crud.permite_excluir and self._pode("delete")
        linhas = []
        for objeto in contexto["object_list"]:
            linhas.append({
                "objeto": objeto,
                "celulas": [{"valor": resolver_campo(objeto, c.campo), "tipo": c.tipo} for c in crud.colunas],
                "url_detalhe": crud.link_detalhe(objeto),
                "url_editar": crud.url("editar", objeto.pk) if pode_editar and crud.pode_editar(objeto) else None,
                "url_excluir": crud.url("excluir", objeto.pk) if pode_excluir and crud.pode_excluir(objeto) else None,
            })
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        contexto.update(
            linhas=linhas,
            colunas=crud.colunas,
            termo=self.request.GET.get("q", ""),
            filtros=[
                {"f": f, "valor": self.request.GET.get(f.parametro, ""), "opcoes": [(str(v), r) for v, r in f.opcoes()]}
                for f in crud.filtros
            ],
            parametros=parametros.urlencode(),
            tem_acoes=any(l["url_detalhe"] or l["url_editar"] or l["url_excluir"] for l in linhas),
        )
        return contexto


class DetalheView(CrudMixin, DetailView):
    context_object_name = "objeto"

    def get_template_names(self):
        return [self.crud.template_detalhe]

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        objeto = self.object
        contexto.update(
            titulo_pagina=str(objeto),
            url_editar=(
                self.crud.url("editar", objeto.pk)
                if self.crud.permite_editar and self._pode("change") and self.crud.pode_editar(objeto) else None
            ),
            url_excluir=(
                self.crud.url("excluir", objeto.pk)
                if self.crud.permite_excluir and self._pode("delete") and self.crud.pode_excluir(objeto) else None
            ),
        )
        contexto.update(self.crud.contexto_detalhe(self.request, objeto))
        return contexto


class FormularioMixin(CrudMixin):
    def get_template_names(self):
        return [self.crud.template_form]

    def get_form_class(self):
        return self.crud.form_class

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs.update(self.crud.form_kwargs(self.request))
        return kwargs

    def montar_formsets(self, data=None, files=None, instance=None):
        instance = instance if instance is not None else self.object
        return [
            (prefixo, classe(data, files, instance=instance, prefix=prefixo), titulo, ajuda)
            for prefixo, titulo, classe, ajuda in self.crud.formsets
        ]

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        formsets = kwargs.get("formsets") or self.montar_formsets()
        contexto["formsets"] = [
            {"prefixo": p, "formset": f, "titulo": t, "ajuda": a} for p, f, t, a in formsets
        ]
        contexto["editando"] = bool(self.object and self.object.pk)
        contexto["titulo_pagina"] = (
            f"Editar {self.crud.singular}" if contexto["editando"] else f"Adicionar {self.crud.singular}"
        )
        return contexto

    def processar(self, request):
        form = self.get_form()
        formsets = self.montar_formsets(request.POST, request.FILES, form.instance)
        validos = [form.is_valid()] + [f.is_valid() for _, f, _, _ in formsets]
        if all(validos):
            try:
                with transaction.atomic():
                    self.object = self.crud.salvar(request, form, [(p, f) for p, f, _, _ in formsets])
            except (ValidationError, ProtectedError, RestrictedError, IntegrityError) as erro:
                for mensagem in mensagens_de_erro(erro):
                    form.add_error(None, mensagem)
            else:
                messages.success(request, "Registro salvo com sucesso.")
                return HttpResponseRedirect(self.crud.url("lista"))
        messages.error(request, "Revise os campos destacados.")
        return self.render_to_response(self.get_context_data(form=form, formsets=formsets))


class CriarView(FormularioMixin, CreateView):
    acao = "add"

    def post(self, request, *args, **kwargs):
        self.object = None
        return self.processar(request)


class EditarView(FormularioMixin, UpdateView):
    acao = "change"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and self.has_permission():
            objeto = get_object_or_404(self.get_queryset(), pk=kwargs["pk"])
            if not self.crud.pode_editar(objeto):
                messages.error(request, "Este registro não pode mais ser editado.")
                return redirect(self.crud.url("lista"))
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        return self.processar(request)


class ExcluirView(CrudMixin, View):
    acao = "delete"
    http_method_names = ["post"]

    def post(self, request, pk):
        objeto = get_object_or_404(self.crud.model, pk=pk)
        nome = str(objeto)
        try:
            with transaction.atomic():
                self.crud.excluir(request, objeto)
        except (ValidationError, ProtectedError, RestrictedError, IntegrityError) as erro:
            for mensagem in mensagens_de_erro(erro):
                messages.error(request, mensagem)
        else:
            messages.success(request, f"Registro excluído: {nome}.")
        return redirect(self.crud.url("lista"))
