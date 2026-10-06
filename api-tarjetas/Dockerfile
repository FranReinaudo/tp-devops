FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build

WORKDIR /src

COPY ApiTarjetas.csproj .
RUN dotnet restore

COPY . .
RUN dotnet publish ApiTarjetas.csproj -c Release -o /app/publish --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:8.0

WORKDIR /app

COPY --from=build /app/publish .

ENTRYPOINT ["dotnet", "ApiTarjetas.dll"]