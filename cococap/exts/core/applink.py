from discord import Interaction, app_commands
from discord.ext import commands

from cococap.services import app_accounts


class AppLinkCog(commands.Cog):
    """Link the standalone app to your save."""

    @app_commands.command(name="applink", description="Get a one-time code to sign up in the Coconut Capitalist app.")
    async def applink(self, interaction: Interaction):
        """Only the player sees the code (ephemeral). Using the code again for a save with an account resets its log-in."""
        code = await app_accounts.make_link_code(interaction.user.id)
        minutes = app_accounts.CODE_SECONDS // 60
        await interaction.response.send_message(
            f"Your app code: **`{code}`**\nType it on the app's sign-up page within {minutes} minutes. It works once.\n"
            "Already have an account? Signing up again with a new code replaces your username and password.",
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(AppLinkCog())
