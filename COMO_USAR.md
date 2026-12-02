# Como usar o TRÓPICO

## Aplicativo Android

1. Abra o arquivo `Tropico-Tunes-Android.apk` no celular Android e toque em **Instalar**.
2. Se o Android solicitar, permita a instalação de apps pelo aplicativo que abriu o APK.
3. Toque em **Trópico Tunes** na lista de aplicativos e aguarde a preparação inicial do banco.
4. Use **Entrar** com uma das contas de demonstração abaixo. A conta de administrador libera o painel na opção **Conta**.

O APK é para Android 7.0 ou superior em aparelhos de 64 bits (ARM64 ou x86-64).
Contas, pedidos e estoque são salvos no próprio aparelho. A desinstalação apaga
os dados locais. Pagamento e frete são simulações. No app, digite o endereço
manualmente ou use a consulta de CEP. A consulta, as fontes e algumas imagens
dependem de internet.

## Instalação simples no Windows

1. Dê dois cliques em `Instalar-Tropico-Tunes.exe`.
2. Avance pelo instalador e mantenha marcada a criação do atalho, se desejar.
3. Abra **Trópico Tunes** pela Área de Trabalho ou pelo Menu Iniciar.
4. Aguarde alguns segundos na primeira abertura. O sistema prepara o banco e
   abre a loja automaticamente no navegador.
5. Minimize a janela do Trópico Tunes enquanto estiver usando a loja. Clique em
   **Encerrar** nessa janela quando quiser desligar o servidor local.

Não é necessário instalar Python nem executar comandos. Se o aplicativo já
estiver aberto, clicar novamente no atalho apenas abre a loja no navegador.

O banco, as contas e os pedidos ficam em
`%LOCALAPPDATA%\TropicoTunes\data\tropico.db`. A desinstalação do programa não
remove automaticamente esses dados.

### Versão portátil

Extraia todo o conteúdo de `Tropico-Tunes-Portable-Windows.zip` e execute
`TropicoTunes.exe`. Não mova apenas o `.exe`: a pasta `_internal` precisa ficar
ao lado dele.

## Loja estática (GitHub Pages)

A versão estática não exige instalação do Flask. Para testá-la no computador, execute na pasta do projeto:

```powershell
python -m http.server 8765 --bind 127.0.0.1
```

Abra <http://127.0.0.1:8765/>. A sacola, os dados da conta e os pedidos demonstrativos são mantidos somente no navegador. Use o cupom `BEMVINDO10` no checkout. Nenhuma cobrança ou entrega real é criada.

---

O terminal é usado somente para iniciar o servidor Flask. Depois que o servidor estiver ligado, todo o sistema é utilizado normalmente pelo navegador.

## Uso de desenvolvimento no Windows

Se o ambiente de desenvolvimento do projeto já foi instalado, dê dois cliques em `iniciar.bat`.

O terminal permanecerá aberto enquanto o servidor estiver funcionando. Em seguida, abra:

<http://127.0.0.1:5000>

Para desligar o sistema, volte ao terminal e pressione `Ctrl + C`.

## Primeira instalação

Abra o PowerShell dentro da pasta do projeto e execute:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
flask --app run.py seed
```

O comando `seed` cria as tabelas, dez produtos e as contas de demonstração. Ele deve ser executado somente na primeira instalação.

Depois, inicie o servidor:

```powershell
flask --app run.py run --debug
```

## Como entrar

### Loja e conta do cliente

1. Acesse <http://127.0.0.1:5000>.
2. Clique em **Entrar**.
3. Use `cliente@tropico.com.br` e a senha `Cliente@123`.
4. Explore o catálogo, selecione tamanho e cor e adicione produtos à sacola.
5. No checkout, use o cupom `BEMVINDO10` se desejar.
6. Escolha uma forma de pagamento simulada e confirme o pedido.
7. Consulte o andamento em **Meus pedidos**.

### Painel administrativo

1. Entre com `admin@tropico.com.br` e a senha `Admin@123`.
2. Acesse <http://127.0.0.1:5000/admin>.
3. Utilize o menu para gerenciar produtos, estoque, pedidos, clientes, cupons e relatórios.

## Observações importantes

- O pagamento e o frete são simulações de demonstração.
- Nunca informe dados reais de cartão.
- O servidor de desenvolvimento do Flask é adequado apenas para uso local.
- O GitHub Pages publica a loja estática da raiz do repositório. Para usar o painel administrativo, autenticação real, banco de dados ou pagamentos reais, ainda é necessária uma hospedagem compatível com Python/Flask.
