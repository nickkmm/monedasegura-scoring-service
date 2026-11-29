"""Fictitious Colombian names for seed customers: a full name is `first surname1 surname2`."""

FIRST_NAMES = (
    "Alejandro", "Andrés", "Camilo", "Carlos", "Daniel", "David", "Diego", "Felipe",
    "Fernando", "Jorge", "José", "Juan", "Julián", "Luis", "Mateo", "Miguel",
    "Nicolás", "Santiago", "Sebastián", "Samuel", "Esteban", "Óscar", "Ricardo", "Javier",
    "Ana", "Andrea", "Camila", "Carolina", "Catalina", "Daniela", "Diana", "Gabriela",
    "Isabella", "Juliana", "Laura", "Luisa", "María", "Mariana", "Natalia", "Paola",
    "Sara", "Sofía", "Valentina", "Valeria", "Ximena", "Lucía", "Manuela", "Paula",
)  # fmt: skip

SURNAMES = (
    "Rodríguez", "Gómez", "González", "Martínez", "García", "López", "Hernández", "Sánchez",
    "Ramírez", "Pérez", "Díaz", "Muñoz", "Rojas", "Moreno", "Jiménez", "Vargas",
    "Castro", "Gutiérrez", "Álvarez", "Romero", "Suárez", "Torres", "Ruiz", "Ortiz",
    "Herrera", "Valencia", "Quintero", "Restrepo", "Cardona", "Ospina", "Mejía", "Osorio",
    "Castaño", "Giraldo", "Zapata", "Arango", "Cárdenas", "Salazar", "Montoya", "Londoño",
    "Becerra", "Patiño", "Rincón", "Duarte", "Cortés", "Aguilar", "Parra", "Mora",
)  # fmt: skip


def full_name(first: str, surname1: str, surname2: str) -> str:
    return f"{first} {surname1} {surname2}"[:120]
