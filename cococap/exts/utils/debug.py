import os
import discord
from discord import app_commands
from discord.ext import commands
from cococap import constants
from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import smithing
from cococap.user import User
from utils.custom_embeds import CustomEmbed, SuccessEmbed
from enum import Enum

_THIS_FILE = os.path.abspath(__file__)

ADMIN_ID = constants.OWNER_ID


class ReportTypes(Enum):
    BUG = "bug"
    USER = "user"


class ManualEmbedModal(discord.ui.Modal, title="Embed Creation"):
    embed_title = discord.ui.TextInput(label="Title")
    description = discord.ui.TextInput(label="Description", style=discord.TextStyle.paragraph)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title=self.embed_title,
            description=self.description,
            color=discord.Color.green(),
        )
        await interaction.response.send_message(embed=embed)


class ReportModal(discord.ui.Modal, title="Report an issue"):
    subject = discord.ui.TextInput(label="Issue")
    description = discord.ui.TextInput(label="Description", style=discord.TextStyle.paragraph)

    def __init__(self, report_type: str, message: discord.Message):
        super().__init__()
        self.report_type: ReportTypes = report_type
        self.message = message
        if report_type == ReportTypes.BUG:
            self.color = discord.Color.red()
        if report_type == ReportTypes.USER:
            self.color = discord.Color.orange()

    async def on_submit(self, interaction: discord.Interaction):
        owner = await interaction.client.fetch_user(ADMIN_ID)
        embed = (
            discord.Embed(
                title=f"{self.report_type.value.capitalize()} Report: {self.subject}",
                color=self.color,
            )
            .add_field(name="Description", value=f"*{self.description}*", inline=False)
            .set_footer(text="Submitted on: " + interaction.created_at.strftime("%c"))
        ).set_author(icon_url=interaction.user.display_avatar, name=interaction.user.global_name)

        guild = self.message.guild.id
        channel = self.message.channel.id
        message = self.message.id
        jump_link = f"https://discordapp.com/channels/{guild}/{channel}/{message}"
        embed.add_field(name="Jump to:", value=f"{jump_link}")

        users = f"Submitted: {interaction.user.mention}"
        if self.report_type == ReportTypes.USER:
            # Add the reported user
            users += f"\nReported: {self.message.author.mention}"
        embed.add_field(name="Users:", value=users)

        await owner.send(embed=embed)
        await interaction.response.send_message(
            embed=SuccessEmbed(title="Report submitted!", desc="Thanks for your feedback."),
            ephemeral=True,
        )


class DebuggingCommands(commands.Cog, name="Debugging Commands"):
    def __init__(self, bot):
        self.bot: commands.Bot = bot

        # These are context menu commands which can be used when right clicking a user in discord
        self.report_msg = app_commands.ContextMenu(
            name="report user", callback=self.report_msg_context
        )
        self.report_bug = app_commands.ContextMenu(
            name="report bug", callback=self.report_bug_context
        )

    async def cog_load(self) -> None:
        self.bot.tree.add_command(self.report_msg)
        self.bot.tree.add_command(self.report_bug)

    async def cog_unload(self) -> None:
        self.bot.tree.remove_command(self.report_msg)
        self.bot.tree.remove_command(self.report_bug)

    async def cog_check(self, ctx: commands.Context):
        # Only admin can use prefixed commands in here
        return ctx.author.id == ADMIN_ID

    async def interaction_check(self, interaction):
        # Only admins can use slash commands in here
        return interaction.user.id == ADMIN_ID

    @app_commands.command(name="admin_pay", description="Admin: Pay any user bits.")
    @app_commands.checks.has_permissions(administrator=True)  # Only admins see it
    async def admin_pay(self, interaction: discord.Interaction, user: discord.User, amount: int):
        payee = await User.get(user.id)
        await payee.add_bits(amount)
        paid_embed = discord.Embed(
            title="Updated balance.",
            description=f"Updated {user.name}'s ({user.display_name}) balance by **{amount:,}** bits.",
            color=discord.Color.red(),
        )
        await interaction.response.send_message(embed=paid_embed)

    # --- admin gear commands (testing): give any item, or a finished tool/weapon with chosen tier and traits ---------------------

    async def _item_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        reg = get_registry()
        cur = current.lower()
        hits = [i for i in reg.items.values() if cur in i.id.lower() or cur in i.name.lower()]
        return [app_commands.Choice(name=f"{i.name} ({i.id})"[:100], value=i.id) for i in hits[:25]]

    async def _trait_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Traits that fit the kind picked so far in this command (Discord sends the filled-in arguments with the autocomplete)."""
        rules = get_registry().smithing
        kind = getattr(interaction.namespace, "kind", None)
        pool = rules.traits_for(kind) if kind else rules.trait_pool
        cur = current.lower()
        return [app_commands.Choice(name=t.name, value=t.id) for t in pool if cur in t.id.lower() or cur in t.name.lower()][:25]

    @app_commands.command(name="admin_give_item", description="Admin: Give any item (stackable items, or a part of a tier) to a user.")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(item="Item id or name", amount="How many", user="Who gets it (default: you)", tier="Parts only: the part's tier 1-8")
    @app_commands.autocomplete(item=_item_choices)
    async def admin_give_item(
        self, interaction: discord.Interaction, item: str, amount: int = 1, user: discord.User | None = None, tier: int = 1
    ):
        reg = get_registry()
        if reg.get_item(item) is None:
            await interaction.response.send_message(f"No item with id `{item}`.", ephemeral=True)
            return
        target = await User.get((user or interaction.user).id)
        if item.startswith("part_"):  # parts are unique instances with a tier, not stack counts
            for _ in range(max(1, min(amount, 25))):
                await target.give_instance(item, rolled={"tier": tier}, traits=[])
        else:
            await target.add_item(item, amount)
        await interaction.response.send_message(f"Gave **{amount}x {reg.item(item).name}** to {(user or interaction.user).display_name}.")

    @app_commands.command(name="admin_give_weapon", description="Admin: Give a finished tool or weapon with parts of one tier and chosen traits.")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(kind="Tool or weapon kind", tier="Tier of all its parts (1-8)", quality="Quality grade", user="Who gets it (default: you)")
    @app_commands.choices(kind=[app_commands.Choice(name=k, value=k) for k in smithing.KINDS],
                          quality=[app_commands.Choice(name=n, value=n) for n in ("Crude", "Fine", "Superb", "Masterwork")])
    @app_commands.autocomplete(trait1=_trait_choices, trait2=_trait_choices, trait3=_trait_choices)
    async def admin_give_weapon(
        self, interaction: discord.Interaction, kind: str, tier: int = 5, quality: str = "Crude", trait1: str | None = None,
        trait2: str | None = None, trait3: str | None = None, user: discord.User | None = None,
    ):
        target = await User.get((user or interaction.user).id)
        try:
            tool = await smithing.grant_tool(target, kind, tier, [t for t in (trait1, trait2, trait3) if t], quality)
        except GameRuleError as e:
            await interaction.response.send_message(str(e), ephemeral=True)
            return
        await interaction.response.send_message(f"Gave a **tier {tier} {quality} {kind}** (id {tool.id}) to {(user or interaction.user).display_name}.")

    async def report_bug_context(self, interaction: discord.Interaction, message: discord.Message):
        modal = ReportModal(report_type=ReportTypes.BUG, message=message)
        await interaction.response.send_modal(modal)

    async def report_msg_context(self, interaction: discord.Interaction, message: discord.Message):
        modal = ReportModal(report_type=ReportTypes.USER, message=message)
        modal.subject.default = f"{message.author.name}"
        await interaction.response.send_modal(modal)

    @commands.command(name="Ping")
    async def ping(self, ctx):
        embed = discord.Embed(
            title="Ping requested.",
            description=f"**Pong!** {round(self.bot.latency * 1000)}ms",
            color=discord.Color.purple(),
        )
        embed.set_footer(text=f"Ran from {_THIS_FILE}")
        await ctx.send(embed=embed)

    @commands.command(name="Reset")
    async def reset(self, ctx):
        user = await User.get(ctx.author.id)
        await user.reset_cooldowns()
        embed = CustomEmbed(desc="RESET! RESET! RESET!")
        await ctx.send(embed=embed)

    @commands.command(name="sync")
    async def sync(self, ctx, scope: str = None):
        if scope == "clean":
            # Fixes "every command shows twice": commands were synced BOTH globally and to this guild. Keep the guild copy, remove the global one.
            guild = ctx.guild
            self.bot.tree.copy_global_to(guild=guild)
            await self.bot.tree.sync(guild=guild)
            self.bot.tree.clear_commands(guild=None)  # (in memory; the next start loads them again)
            await self.bot.tree.sync()  # an empty global list removes the global copies from Discord
            embed = SuccessEmbed(title="Cleaned", desc="Commands now exist only in this server. Restart the bot, then use `sync` (no argument) from now on. It can take a minute for Discord to drop the duplicates.")
        elif scope == "global":
            sync = await self.bot.tree.sync()
            embed = discord.Embed(
                title="Syncing...",
                description=f"Job: {'SUCCESS' if sync else 'FAILED'}",
                color=discord.Color.green() if sync else discord.Color.red(),
            )
        else:
            # Guild-scoped sync of the current guild: instant, unlike global syncs.
            guild = ctx.guild
            self.bot.tree.copy_global_to(guild=guild)
            sync = await self.bot.tree.sync(guild=guild)
            title = "Syncing locally..."
            embed = SuccessEmbed(title=title, desc=f"Synced commands: {sync}")
        await ctx.send(embed=embed)

    @commands.command()
    @commands.has_permissions(manage_messages=True)
    async def clear(self, ctx: commands.Context, amount: int):
        await ctx.channel.purge(limit=min(max(amount, 1), 100) + 1)

    @app_commands.command(name="embed", description="Create an embed.")
    async def embed(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ManualEmbedModal())


async def setup(bot):
    await bot.add_cog(DebuggingCommands(bot))
