# Projeto LancamentoHoras

Aplicação Python para controle e lançamento de horas.

## Como executar

1. (Opcional) Crie um ambiente virtual:
   ```sh
   python -m venv .venv
   # Ative o ambiente:
   # Windows (PowerShell):
   .venv\Scripts\Activate.ps1
   # Windows (CMD):
   .venv\Scripts\activate.bat
   # Linux/Mac:
   source .venv/bin/activate
   ```
2. Instale as dependências:
   ```sh
   pip install -r requirements.txt
   ```
3. Execute a aplicação (Flask):
   ```sh
   python app.py
   ```

## Fluxo de trabalho com Git

- Branch principal: `master` (código estável).
- Branch de desenvolvimento: `develop` (novas funcionalidades).
- Fluxo sugerido:
  1. Atualize sua cópia local:
     ```sh
     git checkout develop
     git pull
     ```
  2. Crie uma branch para a feature/correção:
     ```sh
     git checkout -b feature/nome-da-feature
     ```
  3. Faça commits pequenos e descritivos:
     ```sh
     git add .
     git commit -m "feat: descrição curta da mudança"
     ```
  4. Envie a branch para o GitHub:
     ```sh
     git push -u origin feature/nome-da-feature
     ```
  5. Abra um Pull Request da sua branch para `develop` no GitHub.


