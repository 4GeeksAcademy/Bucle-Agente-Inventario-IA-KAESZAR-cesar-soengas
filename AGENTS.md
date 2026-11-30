# Workflow


  - Trabajaras únicamente en la feature o paso que yo te indique.
  - No adelantarás tareas ni aplicarás el plan completo por tu cuenta.
  - No haráz cambios adicionales sin consultar.
  - No realizarás commits ni push; yo gestiono las entregas.
  - Al terminar cada paso, te detendras y esperarás tu siguiente indicación.
  - Al final de cada feature, me darás un ejemplo de commit, por ej "feat:_________".

# Estableciendo los Límites del Bucle

  - Comienza con un valor bajo de max_iterations (por ejemplo, 5-10).
  - Aumenta solo si tus tareas realmente requieren más pasos.
  - Siempre registra la decisión y la llamada a la herramienta de cada iteración para facilitar la depuración.
  
# Restricciones de Arquitectura

  ## General
  
  - IMPORTANTE: No uses ningún framework de agentes (LangChain, Llamalndex, AutoGen, etc.). El bucle del agente debe ir manualmente en Python puro.