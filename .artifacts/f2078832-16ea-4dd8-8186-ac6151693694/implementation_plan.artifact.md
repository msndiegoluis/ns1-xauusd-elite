# Implementação de Diálogo de Avaliação (5 Estrelas)

Este plano descreve a adição de um diálogo discreto que solicita ao usuário uma avaliação de 5 estrelas na Google Play Store. O diálogo será exibido após um certo número de usos do app para garantir que não seja intrusivo.

## Alterações Propostas

### Recursos (Strings)

Adicionaremos as strings necessárias para o diálogo em Inglês (padrão) e Português.

#### [MODIFY] [strings.xml](file:///run/media/diego/BKP/AndroidStudioProjects/SignalFX/app/src/main/res/values/strings.xml)
#### [MODIFY] [strings.xml](file:///run/media/diego/BKP/AndroidStudioProjects/SignalFX/app/src/main/res/values-pt/strings.xml)

### Lógica de Negócio

Criaremos uma classe utilitária para gerenciar quando o diálogo deve ser exibido, evitando que ele apareça toda vez que o app é aberto.

#### [NEW] [RateHelper.kt](file:///run/media/diego/BKP/AndroidStudioProjects/SignalFX/app/src/main/java/com/ns1/signalfx/utils/RateHelper.kt)
- Gerenciar contagem de aberturas do app.
- Armazenar se o usuário já avaliou ou pediu para não ser incomodado.
- Exibir o diálogo após X aberturas (ex: 3).

### Atividade Principal

Integraremos o `RateHelper` na `MainActivity`.

#### [MODIFY] [MainActivity.kt](file:///run/media/diego/BKP/AndroidStudioProjects/SignalFX/app/src/main/java/com/ns1/signalfx/MainActivity.kt)
- Chamar a verificação de avaliação no `onCreate`.

## Plano de Verificação

### Testes Manuais
1. Abrir o app e verificar se o diálogo aparece após o número configurado de aberturas.
2. Clicar em "Dar 5 Estrelas" e verificar se redireciona para a Play Store.
3. Clicar em "Depois" e verificar se o diálogo fecha e reaparece após outro intervalo (ou se apenas fecha).
4. Verificar se o diálogo é visualmente discreto e não bloqueia fluxos críticos imediatamente.
