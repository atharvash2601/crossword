from app.agent.agent import SupportAgent


def main():
    agent = SupportAgent()

    print("Aster & Row Support Agent")
    print("Type 'exit' to quit.\n")

    while True:

        user_message = input("You: ").strip()

        if user_message.lower() == "exit":
            break

        if not user_message:
            continue

        try:
            response = agent.respond(
                user_message
            )

            print("\nAgent:")
            print(response)
            print()

        except Exception as error:
            print(
                f"\nAgent error: {error}\n"
            )


if __name__ == "__main__":
    main()