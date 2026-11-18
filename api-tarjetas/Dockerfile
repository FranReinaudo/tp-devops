FROM mcr.microsoft.com/dotnet/sdk:8.0-noble AS build

WORKDIR /src

COPY ApiTarjetas.csproj .
RUN dotnet restore

COPY . .
RUN dotnet publish ApiTarjetas.csproj -c Release -o /app/publish --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:8.0-noble

WORKDIR /app

COPY --from=build /app/publish .

USER app

EXPOSE 8080

ENTRYPOINT ["dotnet", "ApiTarjetas.dll"]
