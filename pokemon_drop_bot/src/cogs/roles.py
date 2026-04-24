from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands


class RolesCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="role_optin", description="Give yourself an alert role.")
    async def role_optin(self, interaction: discord.Interaction, role: discord.Role) -> None:
        if role.is_default() or role.managed:
            await interaction.response.send_message("That role cannot be self-assigned.", ephemeral=True)
            return
        await interaction.user.add_roles(role, reason="User opted into alert role")
        await interaction.response.send_message(f"You now have {role.mention}.", ephemeral=True)

    @app_commands.command(name="role_optout", description="Remove an alert role from yourself.")
    async def role_optout(self, interaction: discord.Interaction, role: discord.Role) -> None:
        if role.is_default() or role.managed:
            await interaction.response.send_message("That role cannot be self-removed.", ephemeral=True)
            return
        await interaction.user.remove_roles(role, reason="User opted out of alert role")
        await interaction.response.send_message(f"Removed {role.mention} from you.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(RolesCog(bot))
