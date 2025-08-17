import discord
import datetime
from discord.ext import commands
from datetime import datetime
from cogs.data_utils import load_guild_data
import aiosqlite

class Nominations(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.add_listener(self.on_ready, "on_ready")

    async def on_ready(self):
        await self.init_db()

    async def init_db(self):
        self.conn = await aiosqlite.connect('db/nominations.db')
        await self.conn.execute('''
            CREATE TABLE IF NOT EXISTS votes (
                channel_id INTEGER,
                voter_id INTEGER,
                vote TEXT,
                voting_closed BOOLEAN DEFAULT 0,
                PRIMARY KEY (channel_id, voter_id)
            )
        ''')
        await self.conn.execute('''
            CREATE TABLE IF NOT EXISTS tokens (
                user_id INTEGER,
                guild_id INTEGER,
                balance INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, guild_id)
            )
        ''')
        await self.conn.commit()

    async def cog_unload(self):
        await self.conn.close()

    async def update_tokens(self, user_id: int, guild_id: int, amount: int):
        await self.conn.execute('INSERT OR IGNORE INTO tokens (user_id, guild_id, balance) VALUES (?, ?, 0)', (user_id, guild_id))
        await self.conn.execute('UPDATE tokens SET balance = balance + ? WHERE user_id = ? AND guild_id = ?', (amount, user_id, guild_id))
        await self.conn.commit()

    async def get_tokens(self, user_id: int, guild_id: int):
        async with self.conn.execute('SELECT balance FROM tokens WHERE user_id = ? AND guild_id = ?', (user_id, guild_id)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0

    @commands.command()
    async def addtokens(self, ctx, target: str, quantity: int = 2):
        if not ctx.author.guild_permissions.administrator:
            return await ctx.send("You don't have permission to use this command.")
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        alive_role = discord.utils.get(ctx.guild.roles, name=guild_data["alive_role_name"])
        if target == "everyone":
            members = alive_role.members
            mention_text = "everyone"
        else:
            member = ctx.guild.get_member(int(target.strip("<@!>")))
            if not member:
                return await ctx.send("Member not found.")
            members = [member]
            mention_text = member.mention
        for member in members:
            await self.update_tokens(member.id, ctx.guild.id, quantity)
        await ctx.send(f"Added {quantity} tokens to {mention_text}")

    @commands.command()
    async def removetokens(self, ctx, target: str, quantity: int = 2):
        if not ctx.author.guild_permissions.administrator:
            return await ctx.send("You don't have permission to use this command.")
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        alive_role = discord.utils.get(ctx.guild.roles, name=guild_data["alive_role_name"])
        if target == "everyone":
            members = alive_role.members
            mention_text = "everyone"
        else:
            member = ctx.guild.get_member(int(target.strip("<@!>")))
            if not member:
                return await ctx.send("Member not found.")
            members = [member]
            mention_text = member.mention
        for member in members:
            current_balance = await self.get_tokens(member.id, ctx.guild.id)
            if current_balance >= quantity:
                await self.update_tokens(member.id, ctx.guild.id, -quantity)
            else:
                await ctx.send(f"{member.mention} does not have enough tokens to remove.")
        await ctx.send(f"Removed {quantity} tokens from {mention_text}")

    @commands.command()
    async def tokens(self, ctx, channel: discord.TextChannel = None):
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        alive_role = discord.utils.get(ctx.guild.roles, name=guild_data["alive_role_name"])
        if channel is None:
            channel = ctx.channel
        balance = []
        if ctx.author.guild_permissions.administrator:
            for member in channel.members:
                if alive_role in member.roles:
                    bal = await self.get_tokens(member.id, ctx.guild.id)
                    balance.append(f"{member.mention}: {bal} tokens")
        else:
            category = discord.utils.get(ctx.guild.categories, name=guild_data["rc_category_name"])
            if ctx.channel in category.channels:
                if channel is not ctx.channel:
                    await ctx.send("You can only check your tokens balance")
                    return
                for member in channel.members:
                    if alive_role in member.roles:
                        bal = await self.get_tokens(member.id, ctx.guild.id)
                        balance.append(f"{member.mention}: {bal} tokens")
            else:
                await ctx.send("You can only check your tokens balance in your RoleChat")
        await ctx.send("\n".join(balance))

    @commands.command()
    async def intervene(self, ctx, nomination_channel: discord.TextChannel):
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        alive_role = discord.utils.get(ctx.guild.roles, name=guild_data["alive_role_name"])
        if ctx.author.guild_permissions.administrator:
            for member in ctx.channel.members:
                if alive_role in member.roles:
                    messager = member
            current_balance = await self.get_tokens(messager.id, ctx.guild.id)
            if current_balance < 1:
                return await ctx.send("Not enough tokens to intervene.")
            await self.update_tokens(messager.id, ctx.guild.id, -1)
            await nomination_channel.set_permissions(messager, send_messages=True)
            await nomination_channel.send(f"{messager.mention} paid one token to intervene in this nomination.")
        else:
            category = discord.utils.get(ctx.guild.categories, name=guild_data["rc_category_name"])
            if ctx.channel in category.channels:
                for member in ctx.channel.members:
                    if alive_role in member.roles:
                        messager = member
                current_balance = await self.get_tokens(messager.id, ctx.guild.id)
                if current_balance < 1:
                    return await ctx.send("Not enough tokens to intervene.")
                await self.update_tokens(messager.id, ctx.guild.id, -1)
                await nomination_channel.set_permissions(messager, send_messages=True)
                await nomination_channel.send(f"{messager.mention} paid one token to intervene in this nomination.")
            else:
                return await ctx.send("You can only use this command in your RoleChat")

    @commands.command()
    async def accuse(self, ctx, accused: discord.Member, channel_accuser: discord.TextChannel = None):
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        alive_role = discord.utils.get(ctx.guild.roles, name=guild_data["alive_role_name"])
        sponsor_role = discord.utils.get(ctx.guild.roles, name=guild_data["sponsor_role_name"])
        alt_role = discord.utils.get(ctx.guild.roles, name=guild_data["alt_role_name"])
        hidden_role = discord.utils.get(ctx.guild.roles, id=1264205063338066050)
        if ctx.author.guild_permissions.administrator:
            if not channel_accuser:
                channel_accuser = ctx.channel
            for member in channel_accuser.members:
                if alive_role in member.roles:
                    accuser = member
            if not accuser:
                return await ctx.send("No alive player found in the accuser RoleChannel.")
            current_balance = await self.get_tokens(accuser.id, ctx.guild.id)
            if current_balance < 2:
                return await ctx.send("Not enough tokens to accuse.")
            category = discord.utils.get(ctx.guild.categories, name=guild_data["nomination_category_name"])
            if not category:
                return await ctx.send("Nominations aren't set up in this server.")
            overwrites = {
                ctx.guild.default_role: discord.PermissionOverwrite(read_messages=True, send_messages=False),
                alt_role: discord.PermissionOverwrite(read_messages=False),
                accuser: discord.PermissionOverwrite(read_messages=True, send_messages=True),
                accused: discord.PermissionOverwrite(read_messages=True, send_messages=True)
            }
            if hidden_role:
                overwrites[hidden_role] = discord.PermissionOverwrite(read_messages=False)
            channel = await ctx.guild.create_text_channel(f'👉│{accused.name}', overwrites=overwrites, category=category)
            await ctx.send(f'Nomination channel created: {channel.mention}')
            await channel.send(
                f"{alive_role.mention} {sponsor_role.mention}\n"
                f"{accuser.mention} nominated {accused.mention}\n"
                f"You can vote in your RoleChannels with the command\n"
                f".voten {channel.mention} yes/no\n"
                f"Yes means you're voting guilty\n"
                f"No means you're voting not guilty"
            )
            await self.update_tokens(accuser.id, ctx.guild.id, -2)
        else:
            rc_category = discord.utils.get(ctx.guild.categories, name=guild_data["rc_category_name"])
            if ctx.channel in rc_category.channels:
                if not channel_accuser:
                    channel_accuser = ctx.channel
                if channel_accuser == ctx.channel:
                    for member in channel_accuser.members:
                        if alive_role in member.roles:
                            accuser = member
                    if not accuser:
                        return await ctx.send("No alive player found in the accuser RoleChannel.")
                    if accuser == accused:
                        return await ctx.send("You can't nominate yourself")
                    current_balance = await self.get_tokens(accuser.id, ctx.guild.id)
                    if current_balance < 2:
                        return await ctx.send("Not enough tokens to accuse.")
                    category = discord.utils.get(ctx.guild.categories, name=guild_data["nomination_category_name"])
                    if not category:
                        return await ctx.send("Nominations aren't set up in this server.")
                    overwrites = {
                        ctx.guild.default_role: discord.PermissionOverwrite(read_messages=True, send_messages=False),
                        alt_role: discord.PermissionOverwrite(read_messages=False),
                        accuser: discord.PermissionOverwrite(read_messages=True, send_messages=True),
                        accused: discord.PermissionOverwrite(read_messages=True, send_messages=True)
                    }
                    if hidden_role:
                        overwrites[hidden_role] = discord.PermissionOverwrite(read_messages=False)
                    channel = await ctx.guild.create_text_channel(f'👉│{accused.name}', overwrites=overwrites, category=category)
                    await ctx.send(f'Nomination channel created: {channel.mention}')
                    await channel.send(
                        f"{alive_role.mention} {sponsor_role.mention}\n"
                        f"{accuser.mention} nominated {accused.mention}\n"
                        f"You can vote in your RoleChannels with the command\n"
                        f".voten {channel.mention} yes/no\n"
                        f"Yes means you're voting guilty\n"
                        f"No means you're voting not guilty"
                    )
                    await self.update_tokens(accuser.id, ctx.guild.id, -2)
                else:
                    await ctx.send("You can only accuse in your RoleChannel")
            else:
                await ctx.send("You can only accuse in your RoleChannel")

    @commands.command()
    async def voten(self, ctx, nomination_channel: discord.TextChannel, vote: str):
        if vote not in ["yes", "no"]:
            return await ctx.send("Invalid vote. Use 'yes' or 'no'.")
        vote = vote.lower()
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        rc_category = discord.utils.get(ctx.guild.categories, name=guild_data["rc_category_name"])
        if ctx.channel not in rc_category.channels:
            return await ctx.send("You can only vote in your RoleChannel.")
        async with self.conn.execute(
            'SELECT * FROM votes WHERE channel_id = ? AND voter_id = ?',
            (nomination_channel.id, ctx.author.id)
        ) as cursor:
            vote_record = await cursor.fetchone()
        if vote_record:
            await self.conn.execute(
                'UPDATE votes SET vote = ? WHERE channel_id = ? AND voter_id = ?',
                (vote, nomination_channel.id, ctx.author.id)
            )
            await self.conn.commit()
            await ctx.send(f"Your vote has been updated to '{vote}' in {nomination_channel.mention}.")
        else:
            await self.conn.execute(
                'INSERT INTO votes (channel_id, voter_id, vote) VALUES (?, ?, ?)',
                (nomination_channel.id, ctx.author.id, vote)
            )
            await self.conn.commit()
            await ctx.send(f"Your vote ({vote}) has been registered in {nomination_channel.mention}.")

    @commands.command()
    async def showvotesn(self, ctx, channel: discord.TextChannel = None):
        if not ctx.author.guild_permissions.administrator:
            return await ctx.send("You don't have permission to use this command.")
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        category = discord.utils.get(ctx.guild.categories, name=guild_data["nomination_category_name"])
        if not category:
            return await ctx.send("Nominations aren't set up in this server.")
        if not channel:
            channel = ctx.channel
        async with self.conn.execute('SELECT vote, voter_id FROM votes WHERE channel_id = ?', (channel.id,)) as cursor:
            votes = await cursor.fetchall()
        if not votes:
            return await ctx.send(f'No votes recorded for {channel.mention}')
        yes_votes = [self.bot.get_user(voter_id) for vote, voter_id in votes if vote == 'yes']
        no_votes = [self.bot.get_user(voter_id) for vote, voter_id in votes if vote == 'no']
        embed = discord.Embed(title=f"{channel.mention} votes", color=0xff3fb9, timestamp=datetime.now())
        embed.add_field(name=f"Players who voted guilty (yes): {len(yes_votes)}", value="\n".join([f"{user.mention} `[{user.display_name}]`" for user in yes_votes]), inline=False)
        embed.add_field(name=f"Players who voted not guilty (no): {len(no_votes)}", value="\n".join([f"{user.mention} `[{user.display_name}]`" for user in no_votes]), inline=False)
        embed.set_footer(text="Village Game")
        await ctx.send(embed=embed)

    @commands.command()
    async def stopvotes(self, ctx, channel: discord.TextChannel = None):
        if not ctx.author.guild_permissions.administrator:
            return await ctx.send("You don't have permission to use this command.")
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        category = discord.utils.get(ctx.guild.categories, name=guild_data["nomination_category_name"])
        if not category:
            return await ctx.send("Nominations aren't set up in this server.")
        if not channel:
            channel = ctx.channel
        overwrites = channel.overwrites
        for target, perms in overwrites.items():
            if perms.send_messages:
                perms.update(send_messages=False)
                await channel.set_permissions(target, overwrite=perms)
        await self.conn.execute('UPDATE votes SET voting_closed = 1 WHERE channel_id = ?', (channel.id,))
        await self.conn.commit()
        await ctx.send(f'Votes have been stopped for {channel.mention}')

    @commands.command()
    async def resumevotes(self, ctx, channel: discord.TextChannel = None):
        if not ctx.author.guild_permissions.administrator:
            return await ctx.send("You don't have permission to use this command.")
        guild_data = load_guild_data(ctx.guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        category = discord.utils.get(ctx.guild.categories, name=guild_data["nomination_category_name"])
        if not category:
            return await ctx.send("Nominations aren't set up in this server.")
        if not channel:
            channel = ctx.channel
        await self.conn.execute('UPDATE votes SET voting_closed = 0 WHERE channel_id = ?', (channel.id,))
        await self.conn.commit()
        await ctx.send(f'Votes have been resumed for {channel.mention}')

    @commands.command()
    async def clearvotes(self, ctx, guild_id: int = None):
        if not (ctx.author.guild_permissions.administrator or ctx.author.id == 450772749829537793):
            return await ctx.send("You don't have permission to use this command.")
        guild = ctx.guild if guild_id is None else self.bot.get_guild(guild_id)
        if not guild:
            return await ctx.send("Guild not found.")
        guild_data = load_guild_data(guild.name)
        if not guild_data:
            return await ctx.send("Guild data not loaded.")
        category = discord.utils.get(guild.categories, name=guild_data["nomination_category_name"])
        if not category:
            return await ctx.send("Nominations category not found in this server.")
        for channel in category.channels:
            await self.conn.execute('DELETE FROM votes WHERE channel_id = ?', (channel.id,))
        await self.conn.commit()
        await ctx.send(f"All votes have been deleted for the nomination channels in {guild.name}.")

def setup(bot):
    bot.add_cog(Nominations(bot))